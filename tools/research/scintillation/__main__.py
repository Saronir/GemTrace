"""Detached spatial, rocking, flash and utility study with optional camera comparisons."""

import argparse
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time

from ..engine import VERSION, check, digest
from ..firelab.protocol import ROOT, encode
from ..runner import has_writer, run_locked, run_stages, package_tables
from . import study
from .protocol import PROFILES, SCHEMA, manifest, plan, temporal
from .view import document


def execute(db):
    return run_stages(db, (study,), document, study.validate)


def compare(root, a):
    import numpy as np
    from .flashes import compare_measurement

    check(not has_writer(root), "Wait for the active worker")
    check(
        a.measurement is not None and a.measurement.is_file(),
        "Supply --measurement camera.npz",
    )
    check(
        json.loads((root / "progress.json").read_bytes())["phase"] == "verified",
        "Verify the sweep first",
    )
    stamp = json.loads((root / "complete.json").read_bytes())
    raw = (root / "films.csv").read_bytes()
    check(digest(raw) == stamp["files"]["films.csv"], "Film inventory changed")
    index = list(csv.DictReader(raw.decode().splitlines()))
    match = [
        x
        for x in index
        if (x["name"], x["light"], int(x["repeat"])) == (a.name, a.light, a.repeat)
    ]
    check(len(match) == 1, "No matching cut, light and repeat in this sweep")
    item = match[0]
    film = root / "films" / Path(item["file"]).name
    check(
        digest(film.read_bytes()) == item["sha256"], "Simulation film checksum mismatch"
    )
    with np.load(film, allow_pickle=False) as z:
        meta = json.loads(str(z["metadata"]))
        result = compare_measurement(
            a.measurement,
            z["luma"],
            z["angles"],
            meta,
            a.threshold,
            meta["speed_deg_s"],
        )
    result.update(
        film_sha256=item["sha256"],
        measurement_sha256=digest(a.measurement.read_bytes()),
    )
    dest = a.comparison_out or root.with_name(root.name + "-comparison.json")
    with dest.open("x", encoding="utf8") as f:
        f.write(encode(result) + "\n")
    print("Matched comparison", dest)


def cli():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument(
        "action",
        choices=(
            "plan",
            "bench",
            "start",
            "run",
            "status",
            "verify",
            "pack",
            "compare",
        ),
    )
    p.add_argument("--profile", choices=PROFILES, default="work")
    p.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    p.add_argument("--seed", type=int, default=2602)
    p.add_argument("--hours", type=float)
    p.add_argument("--out", type=Path)
    p.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    p.add_argument("--measurement", type=Path)
    p.add_argument("--comparison-out", type=Path)
    p.add_argument("--name", default="oec-5375")
    p.add_argument("--light", default="studio")
    p.add_argument("--repeat", type=int, default=0)
    p.add_argument("--threshold", type=float, default=2.0)
    a = p.parse_args()
    root = (a.out or Path("results/scintillation-" + a.profile)).resolve()
    if a.action == "status":
        print("Worker active" if has_writer(root) else "No active worker", root)
        path = root / "progress.json"
        if path.is_file():
            v = json.loads(path.read_bytes())
            print(
                f"{v['phase']} · {v['arcs']:,} / {v['upper']:,} captures · {v['paths']:,} / {v['path_upper']:,} paths"
            )
        else:
            print("Waiting for first checkpoint")
        return
    if a.action in ("compare", "pack", "verify"):
        check(
            json.loads((root / "manifest.json").read_bytes())["schema"] == SCHEMA,
            "Expected scintillation run",
        )
        if a.action == "compare":
            return compare(root, a)
        if a.action == "pack":
            return package_tables(root, study.TABLES)
    check(
        1 <= a.jobs <= 128
        and (a.hours is None or math.isfinite(a.hours) and a.hours > 0),
        "Use 1..128 jobs and positive hours",
    )
    fp = None
    a.binary = a.binary.resolve()
    if a.action in ("run", "start", "bench"):
        check(
            subprocess.check_output([str(a.binary), "--version"], text=True).strip()
            == "GemTrace " + VERSION,
            "Rebuild the CPU executable",
        )
        fp = digest(a.binary.read_bytes())
    m = manifest(a.profile, a.seed, fp)
    if a.action in ("plan", "bench"):
        info = plan(m)
        for row in info["stages"]:
            print(f"{row['stage']} · {row['arcs']:,} captures · {row['paths']:,} paths")
        print(
            f"{a.profile} · {info['arcs']:,} captures · {info['paths']:,} paths · {len(m['angles'])} frames per sequence"
        )
        if a.action == "bench":
            from concurrent.futures import ThreadPoolExecutor
            from ..firelab.capture import launch, reduce_record

            def bench(i):
                x = temporal(m, "oec-5375", "studio", i, m["angles"][0])
                return reduce_record(launch(a.binary, x))["paths"]

            start = time.monotonic()
            with ThreadPoolExecutor(max_workers=a.jobs) as pool:
                rate = sum(pool.map(bench, range(a.jobs))) / (time.monotonic() - start)
            print(
                f"Short temporal benchmark {rate:,.0f} spectral paths/s. Run time also depends on spatial grids, disk and replay."
            )
        return
    return run_locked(
        a,
        root,
        m,
        plan,
        execute,
        "tools.research.scintillation",
        [],
        lambda raw: manifest(raw["profile"], raw["master"], raw["binary"]),
    )


if __name__ == "__main__":
    try:
        cli()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Repeat the same command to resume.")
    except (
        OSError,
        ValueError,
        KeyError,
        EOFError,
        ImportError,
        subprocess.SubprocessError,
    ) as e:
        sys.exit(f"Scintillation sweep failed: {e}")
