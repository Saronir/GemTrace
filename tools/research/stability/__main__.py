"""GemTrace stability studies. Run from the repository with python3 -m tools.research.stability."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..runner import has_writer, run_locked
from ..engine import VERSION, atomic, check, digest
from ..firelab.capture import Pause, csv_text, launch, reduce_record
from .protocol import (
    CONTROLS_BY_ID,
    FIXED,
    LIGHTS,
    METHODS,
    PROFILES,
    ROOT,
    encode,
    flags,
    manifest,
    plan,
    probes,
    stages,
)
from .view import document

TABLES = (
    "designs",
    "proposals",
    "feasibility",
    "observations",
    "transitions",
    "probes",
    "weights",
    "detector",
    "fields",
    "stacks",
    "depth",
    "prediction",
    "forecasts",
)
RAW_TABLES = ("proposals", "observations", "fields", "forecasts")


def summary(db, tables, status):
    return dict(
        status=status,
        protocol=db.manifest,
        plan=db.total,
        counts=dict(
            arcs=len(db.index),
            paths=sum(v["paths"] for v in db.index.values()),
            max_fire_error=max((v["reconstruction"] for v in db.index.values()), default=0),
        ),
        **{k: v for k, v in tables.items() if k not in RAW_TABLES},
    )


def check_totals(m, t):
    from .decisions import weight_grid
    from .protocol import METRICS, grid_arms

    s = PROFILES[m["profile"]]
    fixed, lights = len(FIXED), len(LIGHTS)
    new = 2 * len(METHODS) * s.starts
    designs = fixed + new
    depth = len(CONTROLS_BY_ID) * lights * s.chunks.bit_length()
    expected = dict(
        designs=designs,
        proposals=new * s.population * s.generations,
        probes=designs * len(probes(s)),
        feasibility=designs * len(stages(s)),
        observations=designs * lights * sum(k for _, _, k in stages(s).values()),
        transitions=2 * len(METHODS) * 5,
        weights=4 * len(list(weight_grid(s.divisions))),
        detector=fixed * lights * len(s.sides) * 4 * len(METRICS),
        fields=fixed * lights * s.repeats * 2 * len({p for a in grid_arms(s).values() for p in a}),
        stacks=depth * m["settings"]["stacks"],
        depth=depth,
        prediction=len(CONTROLS_BY_ID) * lights * 2 * 7,
        forecasts=len(CONTROLS_BY_ID) * lights * 2 * 7 * s.trials,
    )
    check(expected == {k: len(v) for k, v in t.items()}, "Unexpected study table sizes")


def execute(db):
    from .decisions import evaluate_panel, panels, sensitivity
    from .optics import detector_series, references

    m, root = db.manifest, db.root
    tables = {k: [] for k in TABLES}

    def publish(status="running"):
        if db.verify:
            return
        data = summary(db, tables, status)
        atomic(root / "summary.json", encode(data) + "\n")
        atomic(root / "report.html", document(data))

    try:
        publish()
        panels(db, tables, publish)
        evaluate_panel(db, tables, publish)
        sensitivity(tables, PROFILES[m["profile"]])
        publish()
        detector_series(db, tables, publish)
        references(db, tables, publish)
    except (Pause, KeyboardInterrupt) as exc:
        if db.verify:
            raise
        db.phase = "paused"
        publish("paused")
        db.progress(True)
        print("Paused. Repeat the run command to resume.")
        if isinstance(exc, KeyboardInterrupt):
            raise
        return False
    except Exception:
        if not db.verify:
            db.phase = "failed"
            publish("failed")
            db.progress(True)
        raise
    check_totals(m, tables)
    data = summary(db, tables, "complete")
    check(
        all(data["counts"][k] <= db.total[k] for k in ("arcs", "paths")), "Exceeded planned budget"
    )
    check(
        {p.relative_to(root / "raw").as_posix() for p in (root / "raw").rglob("*.json.gz")}
        == {k[:2] + "/" + k + ".json.gz" for k in db.index},
        "Unexpected capture inventory",
    )
    files = {
        "summary.json": encode(data) + "\n",
        "report.html": document(data),
        "captures.csv": csv_text([db.index[k] for k in sorted(db.index)]),
    }
    files.update({name + ".csv": csv_text(rows) for name, rows in tables.items()})
    files["complete.json"] = (
        encode(
            dict(
                manifest=digest(encode(m).encode()),
                files={k: digest(v.encode()) for k, v in files.items()},
            )
        )
        + "\n"
    )
    for name, txt in files.items():
        if db.verify:
            check((root / name).read_bytes() == txt.encode(), "Replay mismatch in " + name)
        else:
            atomic(root / name, txt)
    db.phase = "complete"
    db.progress(True)
    print("Verified" if db.verify else "Complete", encode(data["counts"]), flush=True)
    print(root / "report.html")
    return True


def benchmark(args, m):
    s = PROFILES[m["profile"]]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:

        def run(n):
            def job(i):
                name = CONTROLS_BY_ID[i % 2]
                x = flags(m, name, LIGHTS[i % 3], s.ref_side, n, "bench", i)
                return reduce_record(launch(args.binary, x))["paths"]

            start = time.monotonic()
            count = sum(pool.map(job, range(args.jobs)))
            return count / (time.monotonic() - start)

        run(8)
        rate = run(min(512, s.chunk))
    print(f"{rate:,.0f} paths/s. Approximate camera time {plan(m)['paths'] / rate / 3600:.2f} h.")
    print("Allow extra time for deterministic probes, optics, disk, uneven worker load and replay.")


def cli():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("action", choices=("plan", "bench", "run", "verify", "start", "status"))
    p.add_argument("--profile", choices=PROFILES, default="work")
    p.add_argument("--seed", type=int, default=2401)
    p.add_argument(
        "--stacks", type=int, help="Independent high-depth stacks per control scene, 2..16"
    )
    p.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    p.add_argument(
        "--hours", type=float, help="Soft render time limit. Resume with the same command."
    )
    p.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    check(
        1 <= a.jobs <= 128 and (a.hours is None or math.isfinite(a.hours) and a.hours > 0),
        "Use 1..128 workers and a positive duration",
    )
    root = (a.out or Path("results/stability-" + a.profile)).resolve()
    a.binary = a.binary.resolve()
    if a.action == "status":
        active = has_writer(root)
        print("Worker active" if active else "No active worker")
        if not (root / "progress.json").exists():
            print("Waiting for a first checkpoint at", root)
            return
        info = json.loads((root / "progress.json").read_text())
        print(
            f"{info['phase']} · {info['arcs']:,} captures · {info['paths']:,} / ≤{info['path_upper']:,} paths"
        )
        print("Report", root / "report.html")
        print("Detached log", root.with_name(root.name + ".log"))
        return
    fp = None
    if a.action in ("run", "bench", "start"):
        check(
            subprocess.check_output([str(a.binary), "--version"], text=True).strip()
            == "GemTrace " + VERSION,
            "Wrong version. Rebuild with make.",
        )
        fp = digest(a.binary.read_bytes())
    m = manifest(a.profile, a.seed, a.stacks, fp)
    if a.action in ("plan", "bench"):
        info = plan(m)
        print(
            f"GemTrace {VERSION} · {a.profile} · {a.jobs} workers · {m['settings']['stacks']} stacks"
        )
        for r in info["stages"]:
            print(f"{r['stage']:25} {r['arcs']:6,} arcs {r['paths']:17,} paths")
        print(f"Before reuse {info['arcs']:,} arcs and {info['paths']:,} paths")
        if a.action == "bench":
            benchmark(a, m)
        return
    run_locked(a,root,m,plan,execute,"tools.research.stability",
        ["--stacks",str(a.stacks)] if a.stacks is not None else [],
        lambda raw:manifest(raw["profile"],raw["master"],raw["settings"]["stacks"],raw["binary"]))


if __name__ == "__main__":
    try:
        cli()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Completed captures remain on disk.")
    except (OSError, ValueError, KeyError, EOFError, ImportError, subprocess.SubprocessError) as e:
        sys.exit(f"Stability study failed: {e}")
