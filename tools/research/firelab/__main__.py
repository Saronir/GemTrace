"""Run with python3 -m tools.research.firelab from the GemTrace root."""

import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

from ..engine import atomic, check, digest
from .capture import Pause, Store, csv_text
from .protocol import (
    CONTROLS,
    LIGHTS,
    PROFILES,
    ROOT,
    VERSION,
    encode,
    manifest,
    plan,
    scene_flags,
    specimens,
)

TABLES = (
    "illumination",
    "allocation",
    "variance",
    "depth",
    "native",
    "forecast",
    "lower",
    "restarts",
    "contrasts",
    "proposals",
)


def output(db, tables, status):
    return dict(
        protocol=db.manifest,
        status=status,
        plan=db.total,
        counts={
            "arcs": len(db.index),
            "paths": sum(v["paths"] for v in db.index.values()),
            "worker_seconds": math.fsum(v["seconds"] for v in db.index.values()),
            "max_fire_error": max(
                (v["reconstruction"] for v in db.index.values()), default=0
            ),
        },
        **{k: v for k, v in tables.items() if k != "proposals"},
    )


def execute(db):
    from .lower import run_lower
    from .optical import run_optical
    from .view import document

    m = db.manifest
    tables = {k: [] for k in TABLES}
    root = db.root

    def publish(status="running"):
        if db.verify:
            return
        snap = output(db, tables, status)
        atomic(root / "summary.json", encode(snap) + "\n")
        atomic(root / "report.html", document(snap))

    try:
        # Obtain the fixed-design controls and paired restarts early, even
        # if a later high-depth run needs a second night.
        run_lower(db, tables, publish)
        run_optical(db, tables, publish)
    except Pause:
        publish("paused")
        db.phase = "paused"
        db.progress(True)
        print("Time budget reached. Repeat the same run command to resume.")
        return
    data = output(db, tables, "complete")
    check(all(tables.values()), "Incomplete study")
    check(
        data["counts"]["paths"] <= db.total["paths"]
        and len(db.index) <= db.total["arcs"],
        "Exceeded design budget",
    )
    files = {
        "summary.json": encode(data) + "\n",
        "captures.csv": csv_text([db.index[k] for k in sorted(db.index)]),
    }
    files.update({k + ".csv": csv_text(rows) for k, rows in tables.items()})
    files["report.html"] = document(data)
    files["complete.json"] = (
        encode(
            {
                "manifest": digest(encode(m).encode()),
                "files": {file: digest(txt.encode()) for file, txt in files.items()},
            }
        )
        + "\n"
    )
    for name, txt in files.items():
        if db.verify:
            check(
                (root / name).read_bytes() == txt.encode(),
                "Verification failure in " + name,
            )
        else:
            atomic(root / name, txt)
    if db.verify:
        actual = {p.name.split(".")[0] for p in (root / "raw").glob("*/*.json.gz")}
        check(actual == db.index.keys(), "Unexpected or missing raw files")
    db.phase = "complete"
    db.progress(True)
    print("Verified" if db.verify else "Complete", encode(data["counts"]), flush=True)
    print(root / "report.html")


def benchmark(a, m):
    s = PROFILES[m["profile"]]
    from concurrent.futures import ThreadPoolExecutor

    from .capture import launch, reduce_record

    # Warm up each worker with a short job. Include subprocess and signal overhead.
    with ThreadPoolExecutor(max_workers=a.jobs) as pool:

        def batch(n):
            def item(i):
                f = ("round", "oec")[i % 2]
                x = scene_flags(f, CONTROLS[f], LIGHTS[i % 3], s.side, n, ("bench", i))
                return reduce_record(launch(a.binary, x))["paths"]

            t = time.monotonic()
            paths = sum(pool.map(item, range(a.jobs)))
            return paths / (time.monotonic() - t)

        batch(8)
        rate = batch(min(512, s.levels[-1]))
    print(
        f"Measured {rate:,.0f} camera paths/s. Rough camera time {plan(m)['paths'] / rate / 3600:.2f} h."
    )
    print(
        "Excludes auxiliary optics, disk writes, long-job imbalance and changes in CPU load."
    )


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("plan", "bench", "run", "verify"))
    p.add_argument("--profile", choices=tuple(PROFILES), default="night")
    p.add_argument("--seed", type=int, default=2301)
    p.add_argument(
        "--stacks", type=int, default=1, help="Independent full-depth reference blocks"
    )
    p.add_argument("--jobs", type=int, default=min(os.cpu_count() or 1, 8))
    p.add_argument(
        "--hours", type=float, help="Soft limit, finish in-flight renders then pause"
    )
    p.add_argument("--binary", type=Path, default=ROOT / "build" / "gemtrace")
    p.add_argument("--out", type=Path)
    p.add_argument(
        "--finalists",
        type=Path,
        help="Add fixed specimens from deep-night/finalists/b000/lock-specimens.json",
    )
    a = p.parse_args()
    check(
        1 <= a.jobs <= 128
        and (a.hours is None or (math.isfinite(a.hours) and a.hours > 0)),
        "Use 1..128 workers and a positive time budget",
    )
    root = (a.out or Path("results/fire-" + a.profile)).resolve()
    a.binary = a.binary.resolve()
    verify = a.action == "verify"
    fp = None
    if a.action in ("run", "bench"):
        check(
            subprocess.check_output([str(a.binary), "--version"], text=True).strip()
            == "GemTrace " + VERSION,
            "Wrong GemTrace version. Rebuild with make.",
        )
        fp = digest(a.binary.read_bytes())
    path = root / "manifest.json"
    if verify:
        raw = json.loads(path.read_text())
        m = manifest(
            raw["profile"],
            raw["master"],
            raw["stacks"],
            raw["specimens"],
            raw["binary"],
        )
        check(
            encode(raw) == encode(m) and (root / "complete.json").is_file(),
            "Need a complete matching study to verify",
        )
    else:
        m = manifest(a.profile, a.seed, a.stacks, specimens(a.finalists), fp)
    costs = plan(m)
    if a.action in ("plan", "bench"):
        print(
            f"GemTrace {VERSION} · {a.profile} · {a.jobs} workers · {len(m['specimens'])} specimen sets"
        )
        for v in costs["stages"]:
            print(f"{v['stage']:23} {v['arcs']:8,} arcs {v['paths']:17,} paths")
        print(
            f"Upper bound before reuse {costs['arcs']:,} arcs, {costs['paths']:,} paired camera paths"
        )
        if a.action == "bench":
            benchmark(a, m)
        return
    import fcntl

    root.mkdir(parents=True, exist_ok=True)
    with (root / ".fire.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("Another worker owns this output folder")
        if path.exists():
            check(
                encode(json.loads(path.read_text())) == encode(m),
                "Manifest mismatch. Keep this run and use a different output path for a changed design or binary.",
            )
        else:
            check(
                not any(x.name != ".fire.lock" for x in root.iterdir()),
                "Choose a new output directory",
            )
            atomic(path, encode(m) + "\n")
        if not verify and (root / "complete.json").exists():
            print("Already complete. Replaying verification.")
            verify = True
        with Store(
            root, m, a.binary, a.jobs, a.hours if not verify else None, verify
        ) as db:
            execute(db)


if __name__ == "__main__":
    try:
        cli()
    except KeyboardInterrupt:
        sys.exit(
            "Interrupted. Completed captures are saved. Repeat the same command to resume."
        )
    except (
        OSError,
        ValueError,
        KeyError,
        ImportError,
        subprocess.SubprocessError,
        EOFError,
    ) as exc:
        sys.exit(f"Fire lab: {exc}")
