"""Run GemTrace 0.29.0 paired studies and replay the retained data."""

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from zipfile import BadZipFile

from ..certification.experiment import Experiment, check_inventory
from ..engine import VERSION, check, digest
from ..firelab.protocol import ROOT
from ..runner import has_writer, package_tables, run_locked, run_stages
from . import view
from .protocol import PROFILES, SCHEMA, manifest, plan, stages


def validate(db, t):
    m = db.manifest
    for stage in stages():
        stage.validate(m, t)
    check_inventory(db, t)
    keys = [row["key"] for rows in t.values() for row in rows if "key" in row]
    check(
        len(keys) == len(db.index) and set(keys) == set(db.index),
        "Duplicate or unaccounted measurement keys",
    )


def execute(db):
    return run_stages(db, stages(), view.document, validate)


def cli():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "action", choices=("plan", "run", "start", "status", "verify", "pack")
    )
    p.add_argument("--profile", choices=PROFILES, default="overnight")
    p.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    p.add_argument("--hours", type=float)
    p.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    p.add_argument("--seed", type=int, default=2901)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    root = (a.out or ROOT / "results" / ("paired-" + a.profile)).resolve()
    if a.action == "status":
        print("Worker active" if has_writer(root) else "No active worker", root)
        if not (root / "progress.json").exists():
            print("Waiting for first checkpoint")
            return
        check(
            json.loads((root / "manifest.json").read_bytes())["schema"] == SCHEMA,
            "Wrong paired output directory",
        )
        info = json.loads((root / "progress.json").read_bytes())
        print(
            f"{info['phase']} · {info['arcs']:,} captures · {info['paths']:,} / ≤{info['path_upper']:,} paths"
        )
        if info["phase"] == "verified":
            print("Replay verified.")
            archive = root.with_name(root.name + "-review.zip")
            if archive.is_file():
                print("Review archive", archive)
            else:
                print("Use pack to export the review ZIP.")
        print("Report", root / "report.html")
        print("Log", root.with_name(root.name + ".log"))
        return
    if a.action == "pack":
        m = json.loads((root / "manifest.json").read_bytes())
        check(m["schema"] == SCHEMA, "Wrong suite")
        return package_tables(root, [k for stage in stages() for k in stage.TABLES])
    check(
        1 <= a.jobs <= 128
        and (a.hours is None or 0 < a.hours and math.isfinite(a.hours)),
        "Choose 1..128 jobs and a positive hour limit",
    )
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
            saved["schema"] == SCHEMA,
            "For replay use a v0.29.0 paired study",
        )
        a.profile = saved["profile"]
    m = manifest(a.profile, saved["master"] if a.action == "verify" else a.seed, fp)
    if a.action == "plan":
        z = plan(m)
        print(f"GemTrace {VERSION} · {a.profile} · {a.jobs} slots · seed {a.seed}")
        for r in z["stages"]:
            print(f"{r['stage']:29s} {r['arcs']:6,d} captures {r['paths']:16,d} paths")
        print(
            f"Ceiling {z['arcs']:,} captures, {z['paths']:,} spectral paths plus optical probes."
        )
        print(
            f"Up to {z['grids']:,} refinement grids. Pooling and transport use the same trials."
        )
        if a.profile == "overnight":
            print(
                "Plan for at least 25 GiB free for local linear films, replay and the review ZIP."
            )
        return
    run_locked(
        a,
        root,
        m,
        plan,
        execute,
        "tools.research.paired",
        [],
        lambda raw: manifest(raw["profile"], raw["master"], raw["binary"]),
        Experiment,
    )
    if a.action == "run" and (root / "complete.json").is_file():
        # Package after the replay has succeeded and released its writer lock.
        package_tables(root, [k for stage in stages() for k in stage.TABLES])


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
        sys.exit(f"Paired failed: {exc}")
