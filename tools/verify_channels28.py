"""Trace or replay only the transport and influence stages of the 0.28 pilot."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if __package__ in ("", None):
    sys.path.insert(0, str(ROOT))

from tools.research.certification.experiment import Experiment, check_inventory
from tools.research.engine import atomic, check, digest
from tools.research.firelab.capture import csv_text
from tools.research.firelab.protocol import encode
from tools.research.focus import influence, protocol, transport


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("run", "verify"))
    p.add_argument("--out", type=Path, default=ROOT / "results/channels")
    p.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    p.add_argument("--jobs", type=int, default=4)
    args = p.parse_args()
    check(1 <= args.jobs <= 128, "Choose 1..128 workers")
    root = args.out.resolve()
    binary = args.binary.resolve()
    verify = args.action == "verify"
    config = root / "manifest.json"
    if verify:
        saved = json.loads(config.read_bytes())
        m = protocol.manifest("pilot", 2801, saved["binary"])
        check(encode(saved) == encode(m), "Wrong pilot manifest")
    else:
        check(
            subprocess.check_output([binary, "--version"], text=True).strip()
            == "GemTrace 0.30.0",
            "Rebuild GemTrace 0.30.0",
        )
        m = protocol.manifest("pilot", 2801, digest(binary.read_bytes()))
        root.mkdir(parents=True, exist_ok=True)
        if config.exists():
            check(
                encode(json.loads(config.read_bytes())) == encode(m),
                "Use a new output directory",
            )
        else:
            check(not any(root.iterdir()), "Select an empty output directory")
            atomic(config, encode(m) + "\n")
    stages = (transport, influence)
    rows = {k: [] for stage in stages for k in stage.TABLES}
    plan = [r for stage in stages for r in stage.plan(m)]
    budget = {
        k: sum(r.get(k, 0) for r in plan) for k in ("arcs", "paths", "grids", "probes")
    }
    with Experiment(root, m, binary, args.jobs, None, verify, budget=budget) as db:
        for stage in stages:
            stage.run(db, rows, lambda: None)
            stage.validate(m, rows)
        check_inventory(db, rows)
        for key, group in rows.items():
            path = root / (key + ".csv")
            csv = csv_text(group)
            if verify:
                check(
                    path.read_bytes() == csv.encode(), "Replay mismatch in " + path.name
                )
            else:
                atomic(path, csv)
        print(
            f"{len(db.index)} captures, {sum(v['paths'] for v in db.index.values()):,} spectral paths"
        )
        for r in rows["transport"]:
            if r["metric"] == "fire" and r["arm"] == "matched":
                print(
                    r["name"],
                    r["budget"],
                    r["spp"],
                    "hits, SD and RMSE ratios",
                    r["hit_ratio"],
                    r["sd_ratio"],
                    r["rmse_ratio"],
                )


if __name__ == "__main__":
    main()
