"""Run GemTrace 0.30.0 validation studies and replay the retained data."""

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from functools import partial
from zipfile import BadZipFile

from ..certification.experiment import Experiment, check_inventory
from ..engine import VERSION, check, digest
from ..firelab.protocol import ROOT
from ..runner import has_writer, package_tables, run_locked, run_stages
from . import physical, view
from .protocol import PROFILES, SCHEMA, manifest, plan


def stages(profile):
    if profile == "camera":
        return (physical,)
    from . import audit, adaptive, temporal, tolerance

    return audit, adaptive, tolerance, temporal, physical


def validate(db, t):
    m = db.manifest
    for stage in stages(m["profile"]):
        stage.validate(m, t)
    check_inventory(db, t)
    check(
        {p.name for p in (db.root / "films").glob("*.npz")}
        == {r["file"] for r in t.get("films", [])},
        "Film inventory mismatch",
    )
    # All physical and simulation captures need an explicit observation in one of the tables.
    keys = {row["key"] for rows in t.values() for row in rows if "key" in row}
    check(keys == set(db.index), "Unaccounted measurement keys")


def execute(db, measurements=None):
    db.measurements = measurements
    return run_stages(db, stages(db.manifest["profile"]), view.document, validate)


def cli():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "action", choices=("plan", "run", "start", "status", "verify", "pack")
    )
    p.add_argument("--profile", choices=PROFILES, default="work")
    p.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    p.add_argument("--hours", type=float)
    p.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    p.add_argument("--seed", type=int, default=2701)
    p.add_argument("--out", type=Path)
    p.add_argument(
        "--measurements", type=Path, help="Registered, calibrated NPZ camera recordings"
    )
    a = p.parse_args()
    root = (a.out or ROOT / "results" / ("validation-" + a.profile)).resolve()
    if a.action == "status":
        print("Worker active" if has_writer(root) else "No active worker", root)
        if not (root / "progress.json").exists():
            print("Waiting for first checkpoint")
            return
        info = json.loads((root / "progress.json").read_bytes())
        print(
            f"{info['phase']} · {info['arcs']:,} captures · {info['paths']:,} / ≤{info['path_upper']:,} paths"
        )
        if info["phase"] == "verified":
            print("Replay verified. Use pack to export the review ZIP.")
        print("Report", root / "report.html")
        print("Log", root.with_name(root.name + ".log"))
        return
    if a.action == "pack":
        m = json.loads((root / "manifest.json").read_bytes())
        check(m["schema"] == SCHEMA, "Wrong suite")
        return package_tables(
            root, [k for stage in stages(m["profile"]) for k in stage.TABLES]
        )
    check(
        1 <= a.jobs <= 128
        and (a.hours is None or 0 < a.hours and math.isfinite(a.hours)),
        "Choose 1..128 jobs and a positive hour limit",
    )
    folder = a.measurements.resolve() if a.measurements else None
    inputs = physical.inventory(folder)
    a.binary = a.binary.resolve()
    fp = None
    if a.action in ("start", "run"):
        check(
            subprocess.check_output([a.binary, "--version"], text=True).strip()
            == "GemTrace " + VERSION,
            "Rebuild the matching CPU binary",
        )
        fp = digest(a.binary.read_bytes())
    if a.action == "verify":
        saved = json.loads((root / "manifest.json").read_bytes())
        check(
            saved["schema"] == SCHEMA and saved["physical"]["recordings"] == inputs,
            "For replay use the same measurement directory and v0.30.0 study",
        )
        a.profile = saved["profile"]
    m = manifest(
        a.profile, saved["master"] if a.action == "verify" else a.seed, fp, inputs
    )
    if a.action == "plan":
        z = plan(m)
        print(f"GemTrace {VERSION} · {a.profile} · {a.jobs} slots · seed {a.seed}")
        for r in z["stages"]:
            print(f"{r['stage']:29s} {r['arcs']:6,d} captures {r['paths']:16,d} paths")
        print(
            f"Ceiling {z['arcs']:,} captures, {z['paths']:,} spectral paths plus optical probes."
        )
        print(f"{z['views']} P008 orientations. {len(inputs)} camera recordings.")
        if not inputs:
            print(
                "No camera data. Physical validation awaits measurements. Simulation controls only."
            )
        return
    extra = ["--measurements", str(folder)] if folder else []
    return run_locked(
        a,
        root,
        m,
        plan,
        partial(execute, measurements=folder),
        "tools.research.validation",
        extra,
        lambda raw: manifest(raw["profile"], raw["master"], raw["binary"], inputs),
        Experiment,
    )


if __name__ == "__main__":
    try:
        cli()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Repeat the launch to resume.")
    except (
        ImportError,
        OSError,
        KeyError,
        ValueError,
        BadZipFile,
        EOFError,
        subprocess.SubprocessError,
    ) as exc:
        sys.exit(f"Validation failed: {exc}")
