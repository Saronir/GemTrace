"""Run with python3 -m tools.research.run. A failed run can resume in place."""

import argparse
import csv
import io
import json
import platform
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .design import (
    CONTROLS,
    DOMAINS,
    LEVELS,
    LIGHTS,
    METHODS,
    NAMES,
    OBJECTIVES,
    PROFILES,
    SCALES,
    TOL,
    aggregate,
    preference,
    scenario,
    search,
    violation,
)
from .engine import VERSION, atomic, check, digest, trace

LIMITS = (0.68, 0.35, 0.02)
STRICT = (0.70, 0.08, 0.01)
REPEATS = {
    "spp8": (24, 8, 8192, 64, 4),
    "audit": LEVELS["audit"],
    "spp128": (24, 128, 8192, 64, 4),
    "dense": LEVELS["dense"],
}


def columns(values, prefix=""):
    return {prefix + k: v for k, v in zip(NAMES, values, strict=True)}


def save(path, rows):
    out = io.StringIO()
    table = csv.DictWriter(out, fieldnames=dict.fromkeys(k for r in rows for k in r))
    table.writeheader()
    table.writerows(rows)
    atomic(path, out.getvalue())


def stats(r):
    return {
        **dict(zip(OBJECTIVES, r["obj"], strict=True)),
        **{k: r[k] for k in ("score", "failures", "violation", "n")},
    }


def protocol(args):
    binary_id = digest(args.binary.read_bytes())
    cfg = {
        "protocol": 1,
        "version": VERSION,
        "profile": args.profile,
        "seed": args.seed,
        "sizes": PROFILES[args.profile],
        "binary": binary_id,
        "python": platform.python_version(),
        "levels": {**LEVELS, **REPEATS},
        "limits": args.limits,
        "strict": STRICT,
        "scales": SCALES,
        "names": NAMES,
        "domains": DOMAINS,
        "controls": CONTROLS,
        "lights": LIGHTS,
        "tolerances": TOL,
    }
    return cfg


def execute(args):
    out = args.output
    start = time.monotonic()
    cfg = protocol(args)
    frozen = json.dumps(cfg, indent=2, sort_keys=True)
    contract = out / "manifest.json"
    if contract.exists():
        check(contract.read_text() == frozen, "Manifest mismatch. Use a new output directory.")
    else:
        check(
            not out.exists() or not any(out.iterdir()),
            "Output directory must be empty or contain a matching manifest",
        )
        atomic(contract, frozen)
    pop, gens, blocks, n_train, n_select, n_test, n_repeat = cfg["sizes"]
    runs, panes, sweeps, candidates, shortlist, finals = [], [], [], [], [], []

    def log(label):
        print(f"{time.monotonic() - start:.1f}s | {len(runs)} evaluations | {label}", flush=True)

    def simulate(job):
        r, sc, level = job
        return trace(
            args.binary,
            cfg["binary"],
            out / "cache",
            r["family"],
            r["geometry"],
            cfg["levels"][level],
            sc,
        )

    def batch(rows, scenes, level):
        jobs = [(r, s, level) for r in rows for s in scenes]
        results = []
        for (row, sc, _), x in zip(jobs, pool.map(simulate, jobs), strict=True):
            rid = len(runs)
            m = x["metrics"]
            results.append(m)
            runs.append(
                dict(
                    run=rid,
                    design=row["design"],
                    family=row["family"],
                    method=row["method"],
                    level=level,
                    **{k: v for k, v in sc.items() if k != "offsets"},
                    **columns(row["geometry"]),
                    **columns(sc["offsets"], "delta_"),
                    **columns(x["actual"], "made_"),
                    **m,
                    violation=violation(m, args.limits),
                    strict_violation=violation(m, STRICT),
                    key=x["key"],
                )
            )
            for p, v in zip(x["panes"], x["views"], strict=True):
                panes.append(dict(run=rid, **p, **{"opt_" + k: w for k, w in v.items()}))
            for j, t in enumerate(x["sweep"]):
                sweeps.append(dict(run=rid, step=j, **t))
        n = len(scenes)
        return [aggregate(results[j : j + n], args.limits) for j in range(0, len(results), n)]

    def draw(stage, n, b=0):
        return [scenario(args.seed, stage, b, i) for i in range(n)]

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for b in range(blocks):
            scenes = draw("screen", n_train, b)
            for f in CONTROLS:
                for method in METHODS:

                    def evaluate(rows, f=f, method=method, b=b, scenes=scenes):
                        for row in rows:
                            row.update(family=f, method=method, design=f"{f}-{method}-{b}-{row['id']}")
                        return batch(rows, scenes, "screen")

                    hist, best = search(f, method, args.seed, b, pop, gens, evaluate)
                    for r in hist:
                        candidates.append(
                            dict(
                                design=r["design"],
                                family=f,
                                method=method,
                                block=b,
                                gen=r["gen"],
                                id=r["id"],
                                **columns(r["geometry"]),
                                **stats(r),
                                rank=r["rank"],
                                winner=int(r is best),
                            )
                        )
                    shortlist.append(
                        {
                            "id": b,
                            "family": f,
                            "method": method,
                            "design": best["design"],
                            "geometry": best["geometry"],
                        }
                    )
                    log(f"{b} {f} {method} {best['design']}")
        save(out / "candidates.csv", candidates)
        for row, estimate in zip(
            shortlist, batch(shortlist, draw("select", n_select), "select"), strict=True
        ):
            row.update(estimate)
        for f, geometry in CONTROLS.items():
            for method in METHODS:
                finals.append(
                    min(
                        (r for r in shortlist if r["family"] == f and r["method"] == method),
                        key=preference,
                    )
                )
            finals.append(
                {"design": f + "-control", "family": f, "method": "control", "geometry": geometry}
            )
        save(
            out / "shortlist.csv",
            [
                dict(design=r["design"], block=r["id"], **stats(r), chosen=int(r in finals))
                for r in shortlist
            ],
        )
        lock = [
            dict(design=r["design"], family=r["family"], method=r["method"], **columns(r["geometry"]))
            for r in finals
        ]
        path = out / "locked.json"
        if path.exists():
            check(json.loads(path.read_text()) == lock, "Finalists changed on restart")
        atomic(path, json.dumps(lock, indent=2))
        log("Finalists locked")
        test = draw("audit", n_test)
        for j in range(0, n_test, 16):
            batch(finals, test[j : j + 16], "audit")
            log("Independent audit")
        batch(finals, [dict(sc, stage="matched") for sc in test[: min(n_test, n_select * 2)]], "screen")
        batch(finals, draw("stress", n_repeat), "audit")
        log("Paired replay and lighting stress")
        fixed = [
            dict(s, light="studio", rotation=0.0, yaw=25.0, observer=15.0, offsets=[0.0] * 6)
            for s in draw("repeat", n_repeat)
        ]
        for level in REPEATS:
            batch([r for r in finals if r["method"] == "control"], fixed, level)
            log("Repeat " + level)
    for name, table in [("runs", runs), ("panes", panes), ("sweeps", sweeps)]:
        save(out / (name + ".csv"), table)
    log("Tables complete")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--profile", choices=PROFILES, default="smoke")
    p.add_argument("--seed", type=int, default=20261227)
    p.add_argument(
        "--limits",
        type=float,
        nargs=3,
        default=LIMITS,
        metavar=("MIN_RETURN", "MAX_EXTINCTION", "MAX_WINDOW"),
    )
    args = p.parse_args()
    if not all(0 < x <= 1 for x in args.limits) or not 1 <= args.jobs <= 256:
        p.error("Require limits in (0,1] and 1..256 jobs")
    args.binary = args.binary.resolve()
    execute(args)


if __name__ == "__main__":
    main()
