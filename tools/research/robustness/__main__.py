"""Generate, pause, resume and verify GemTrace's prospective optical study."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..engine import VERSION, atomic, check, digest
from ..firelab.capture import Pause, Store, csv_text, launch, reduce_record
from ..firelab.protocol import ROOT, encode
from ..runner import has_writer, run_locked
from .protocol import ANCHORS, PROFILES, flags, manifest, plan
from .view import document

RAW = (
    "fields",
    "motion_trials",
    "forecasts",
    "proposals",
    "observations",
    "angular_exposures",
)
TABLES = (
    "detector",
    "fire",
    "motion",
    "motion_order",
    "designs",
    "pairs",
    "decisions",
    "angles",
    "checks",
    "probes",
    *RAW,
)


class Experiment(Store):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.grids = set()


def check_tables(db, t):
    s = PROFILES[db.manifest["profile"]]
    u = s.cases
    blocks = 2 * len(s.lengths) * s.starts
    poses = (
        sum(len(v) for v in db.manifest["yaws"].values())
        * len(s.tilts)
        * (len(ANCHORS) + 2)
    )
    cuts = sum(len({*s.fixed, g[4]}) for g in ANCHORS.values()) + 2 * blocks
    expected = {
        "detector": u * 3 * 2 * 4 * s.levels,
        "fire": u * len(s.fire) * 3 * 9,
        "motion": u * len(s.motion) * (1 + len(s.arcs)) * 2 * 3,
        "designs": cuts,
        "pairs": blocks,
        "motion_order": len(s.motion) * len(s.arcs) * 2 * 3 * s.trials,
        "decisions": 2 * (len(s.lengths) + 3),
        "angles": poses,
        "checks": (len(ANCHORS) + 2) * 2,
        "probes": db.total["grids"],
        "proposals": 2 * blocks * s.population * s.generations,
        "observations": cuts * 2 * s.repeats * len(s.rigs),
        "angular_exposures": poses * len(s.rigs),
    }
    for key, source in (
        ("fields", "detector"),
        ("forecasts", "fire"),
        ("motion_trials", "motion"),
    ):
        expected[key] = expected[source] * (s.repeats if key == "fields" else s.trials)
    for key in TABLES:
        check(
            expected[key] == len(t[key]),
            f"Incomplete {key}, expected {expected[key]}, found {len(t[key])}",
        )
    check(
        sum(r["density"] ** 2 for r in t["probes"]) == db.total["probes"],
        "Probe plan mismatch",
    )
    check(
        len(db.index) <= db.total["arcs"]
        and sum(r["paths"] for r in db.index.values()) <= db.total["paths"],
        "Over budget",
    )
    check(
        {f.name for f in (db.root / "directions").glob("*.json")}
        == {k + ".json" for k in db.grids},
        "Direction inventory mismatch",
    )
    check(
        {
            p.relative_to(db.root / "raw").as_posix()
            for p in (db.root / "raw").rglob("*.json.gz")
        }
        == {k[:2] + "/" + k + ".json.gz" for k in db.index},
        "Capture inventory mismatch",
    )


def execute(db):
    from .cuts import sweep
    from .directions import angular
    from .optics import detectors, fire_trials, motion_order, motion_trials

    root = db.root
    t = {k: [] for k in TABLES}

    def snapshot(status):
        return dict(
            protocol=db.manifest,
            plan=db.total,
            status=status,
            counts={
                "arcs": len(db.index),
                "paths": sum(r["paths"] for r in db.index.values()),
                "grids": len(db.grids),
                "max_fire_error": max(
                    (r["reconstruction"] for r in db.index.values()), default=0
                ),
            },
            **{k: v for k, v in t.items() if k not in RAW},
        )

    def publish(status="running"):
        if db.verify:
            return
        db.progress(True)
        data = snapshot(status)
        atomic(root / "summary.json", encode(data) + "\n")
        atomic(root / "report.html", document(data))

    try:
        publish()
        detectors(db, t, publish)
        angular(db, t, publish)
        motion_trials(db, t, publish)
        t["motion_order"] = motion_order(t["motion_trials"])
        sweep(db, t, publish)
        angular(db, t, publish, nominees=True)
        for row in t["decisions"]:
            if row["scope"] != "overall":
                continue
            by_split = {
                x["split"]: x["passed"] for x in t["checks"] if x["name"] == row["name"]
            }
            row["direction_select"] = by_split["select"]
            row["direction_audit"] = by_split["audit"]
            row["eligible"] = (
                row["selected_pass"] and row["audit_pass"] and all(by_split.values())
            )
        fire_trials(db, t, publish)
        check_tables(db, t)
        data = snapshot("complete")
        files = {
            "summary.json": encode(data) + "\n",
            "report.html": document(data),
            "captures.csv": csv_text([db.index[k] for k in sorted(db.index)]),
        }
        files.update({k + ".csv": csv_text(rows) for k, rows in t.items()})
        files["complete.json"] = (
            encode(
                {
                    "manifest": digest(encode(db.manifest).encode()),
                    "files": {k: digest(txt.encode()) for k, txt in files.items()},
                }
            )
            + "\n"
        )
        for name, txt in files.items():
            if db.verify:
                check(
                    (root / name).read_bytes() == txt.encode(),
                    "Replay mismatch in " + name,
                )
            else:
                atomic(root / name, txt)
        db.phase = "complete"
        db.progress(True)
        print(
            "Verified" if db.verify else "Complete", encode(data["counts"]), flush=True
        )
        print(root / "report.html")
        return True
    except (Pause, KeyboardInterrupt) as e:
        if db.verify:
            raise
        db.phase = "paused"
        publish("paused")
        print("Paused. Run the same start command to resume.")
        if isinstance(e, KeyboardInterrupt):
            raise
        return False
    except Exception:
        db.phase = "failed"
        publish("failed")
        raise


def bench(a, m):
    s = PROFILES[m["profile"]]

    def run(i, n):
        name = list(m["cases"])[i % s.cases]
        x = flags(m, name, m["cases"][name][0], s.width, n, "bench", i, n)
        return reduce_record(launch(a.binary, x))["paths"]

    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        for n in (8, min(512, max(s.fire))):
            start = time.monotonic()
            total = sum(pool.map(lambda i, n=n: run(i, n), range(a.jobs)))
            rate = total / (time.monotonic() - start)
    print(
        f"Measured {rate:,.0f} spectral paths/s. Camera estimate {plan(m)['paths'] / rate / 3600:.2f} h."
    )
    print("Allow extra time for optics, directional grids, disk and verification.")


def package_review(root):
    from ..runner import package_tables
    return package_tables(root, TABLES)


def cli():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "action", choices=("plan", "bench", "start", "run", "status", "verify", "pack")
    )
    p.add_argument("--profile", choices=PROFILES, default="night")
    p.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    p.add_argument("--seed", type=int, default=2501)
    p.add_argument(
        "--field", type=float, default=30.0, help="Vertical field of view in degrees"
    )
    p.add_argument(
        "--blur", type=float, default=60.0, help="Gaussian FWHM in arcminutes"
    )
    p.add_argument("--hours", type=float, help="Soft wall limit for this invocation")
    p.add_argument("--out", type=Path)
    p.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    a = p.parse_args()
    root = (a.out or Path("results/robustness-" + a.profile)).resolve()
    if a.action == "pack":
        package_review(root)
        return
    if a.action == "status":
        print("Worker active" if has_writer(root) else "No active worker")
        print("Run", root)
        if not (root / "progress.json").exists():
            print("Waiting for first checkpoint")
            return
        info = json.loads((root / "progress.json").read_text())
        print(
            f"{info['phase']} · {info['arcs']:,} captures · {info['paths']:,} / ≤{info['path_upper']:,} spectral paths"
        )
        print("Report", root / "report.html")
        print("Log", root.with_name(root.name + ".log"))
        return
    check(
        1 <= a.jobs <= 128
        and (a.hours is None or math.isfinite(a.hours) and a.hours > 0),
        "Use 1..128 jobs and positive hours",
    )
    a.binary = a.binary.resolve()
    fp = None
    if a.action in ("run", "start", "bench"):
        check(
            subprocess.check_output([str(a.binary), "--version"], text=True).strip()
            == "GemTrace " + VERSION,
            "Wrong version. Run make in the v0.30.0 checkout.",
        )
        fp = digest(a.binary.read_bytes())
    m = manifest(a.profile, a.seed, fp, a.field, a.blur)
    if a.action in ("plan", "bench"):
        info = plan(m)
        print(
            f"GemTrace {VERSION} · {a.profile} · {a.jobs} jobs · seed {a.seed} · {a.field:g}° · blur {a.blur:g} arcmin"
        )
        for row in info["stages"]:
            print(f"{row['stage']:24} {row['arcs']:6,} arcs {row['paths']:17,} paths")
        print(
            f"Before reuse {info['arcs']:,} arcs and {info['paths']:,} paths. Extra grids {info['grids']:,} with {info['probes']:,} probes."
        )
        if a.action == "bench":
            bench(a, m)
        return
    run_locked(
        a,
        root,
        m,
        plan,
        execute,
        "tools.research.robustness",
        ["--field", str(a.field), "--blur", str(a.blur)],
        lambda raw: manifest(
            raw["profile"], raw["master"], raw["binary"], raw["field"], raw["blur"]
        ),
        Experiment,
    )


if __name__ == "__main__":
    try:
        cli()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Saved captures remain on disk.")
    except (
        OSError,
        ValueError,
        KeyError,
        EOFError,
        ImportError,
        subprocess.SubprocessError,
    ) as exc:
        sys.exit(f"Robustness study failed: {exc}")
