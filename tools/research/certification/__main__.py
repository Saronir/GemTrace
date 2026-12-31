"""Generate, pause, resume and verify GemTrace's adaptive optical certification suite."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..engine import VERSION, check, digest
from ..firelab.capture import launch, reduce_record
from ..firelab.protocol import ROOT
from ..runner import has_writer, run_locked
from .protocol import AUDITS, PROFILES, exposures, manifest, plan
from . import directions, optics, search
from .view import document
from .experiment import Experiment, check_inventory


def studies(profile):
    return (directions,) if profile in AUDITS else (directions, search, optics)


def columns(profile):
    return tuple(k for module in studies(profile) for k in module.TABLES)


def check_tables(db, t):
    for stage in studies(db.manifest["profile"]):
        stage.validate(db.manifest, t)
    check_inventory(db, t)


def execute(db):
    from ..runner import run_stages
    return run_stages(db,studies(db.manifest["profile"]),document,check_tables)


def bench(a, m):
    def run(i, n):
        x = exposures(m, next(iter(m["anchors"])), "select", 0, 0.1)[0]
        x.update(seed=i + 1, spp=n)
        return reduce_record(launch(a.binary, x))["paths"]

    with ThreadPoolExecutor(max_workers=a.jobs) as pool:
        for n in (8, 256):
            start = time.monotonic()
            total = sum(pool.map(lambda i, n=n: run(i, n), range(a.jobs)))
            rate = total / (time.monotonic() - start)
    print(
        f"Measured {rate:,.0f} spectral paths/s. Camera estimate {plan(m)['paths'] / rate / 3600:.2f} h."
    )
    print("Allow extra time for optics, directional grids, disk and verification.")


def package_review(root):
    from ..runner import package_tables

    manifest_file = root / "manifest.json"
    check(manifest_file.is_file(), "No run manifest")
    info = json.loads(manifest_file.read_text())
    from .protocol import SCHEMA

    check(info["schema"] == SCHEMA, "Expected a certification study")
    return package_tables(root, columns(info["profile"]))


def cli():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "action", choices=("plan", "bench", "start", "run", "status", "verify", "pack")
    )
    p.add_argument("--profile", choices=PROFILES, default="work")
    p.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    p.add_argument("--seed", type=int, help="Default 2801 for steep, n2 and p093, 2701 for P008, otherwise 2601")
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
    if a.seed is None:
        a.seed = 2801 if a.profile in ("steep", "n2", "p093") else (2701 if a.profile == "p008" else 2601)
    root = (a.out or Path("results/certification-" + a.profile)).resolve()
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
        if info["phase"] == "verified":
            print("Replay verified. Use pack to export the review archive.")
        elif info["phase"] in ("paused", "failed", "verification incomplete"):
            print("Keep this directory and repeat start with the same settings.")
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
            "Wrong version. Run make in the v0.29.0 checkout.",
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
            f"Before reuse {info['arcs']:,} arcs and {info['paths']:,} paths. At most {info['grids']:,} additional grids across {info['views']} views with ≤{info['probes']:,} probes."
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
        "tools.research.certification",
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
        sys.exit(f"Certification study failed: {exc}")
