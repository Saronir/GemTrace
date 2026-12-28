"""Independent paired optimizer campaigns. Each block starts from scratch and has its own audit."""

import argparse
import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .design import (
    CONTROLS,
    LIGHTS,
    METHODS,
    OBJECTIVES,
    SCALES,
    aggregate,
    scenario,
    search,
    violation,
)
from .engine import VERSION, arguments, atomic, check, digest, trace
from .run import LIMITS, STRICT, columns, save, stats

# Paired methods within a block, independent randomization across blocks.
BUDGETS = {"smoke": (2, 4, 2, 1, 2), "study": (12, 8, 4, 3, 6), "extended": (32, 27, 9, 6, 32)}
LEVELS = {"train": (12, 8, 1024, 32, 2), "low": (16, 8, 4096, 48, 4), "high": (16, 128, 4096, 48, 4)}


def run(out, profile, seed, binary, jobs, replay=False):
    start = time.monotonic()
    path = out / "protocol.json"
    archive = json.loads(path.read_text()) if replay else None
    version = archive["version"] if replay else VERSION
    check(version in ("0.15.0", VERSION), "Unsupported restart archive")
    fp = archive["binary"] if replay else digest(binary.read_bytes())
    cfg = {
        "version": version,
        "protocol": 1,
        "profile": profile,
        "master": seed,
        "budget": BUDGETS[profile],
        "binary": fp,
        "levels": LEVELS,
        "limits": LIMITS,
        "diagnostic": STRICT,
        "scales": SCALES,
        "objectives": OBJECTIVES,
    }
    encoded = json.dumps(cfg, sort_keys=True, indent=2)
    if path.exists():
        check(path.read_text() == encoded, "Restart protocol changed. Use a separate output directory.")
    else:
        check(not out.exists() or not any(out.iterdir()), "Unrecognized output directory")
        atomic(path, encoded)
    blocks, pop, gens, train_n, test_n = cfg["budget"]
    proposals, finals, runs = [], [], []

    def simulate(job):
        design, scene, level = job
        f, x = design["family"], design["geometry"]
        if replay:
            flags = arguments(f, x, LEVELS[level], scene)
            key = digest(json.dumps([fp, flags], sort_keys=True).encode())
            check((out / "cache" / key[:2] / (key + ".json")).exists(), "Missing restart record " + key)
        return trace(None if replay else binary, fp, out / "cache", f, x, LEVELS[level], scene, version)

    def batch(designs, scenes, level):
        tasks = [(c, s, level) for c in designs for s in scenes]
        metrics = []
        for (d, s, _), raw in zip(tasks, pool.map(simulate, tasks), strict=True):
            v = raw["metrics"]
            runs.append(
                dict(
                    design=d["design"],
                    family=d["family"],
                    method=d["method"],
                    level=level,
                    **{k: q for k, q in s.items() if k != "offsets"},
                    **columns(raw["actual"], "made_"),
                    **v,
                    violation=violation(v, LIMITS),
                    strict=violation(v, STRICT),
                    key=raw["key"],
                )
            )
            metrics.append(v)
        n = len(scenes)
        return [aggregate(metrics[i : i + n], LIMITS) for i in range(0, len(metrics), n)]

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for b in range(blocks):
            panel = [scenario(seed, "replicate-train", b, i) for i in range(train_n)]
            for i, s in enumerate(panel):
                s["light"] = LIGHTS[(b + i) % len(LIGHTS)]
            winners = []
            for f in CONTROLS:
                for method in METHODS:

                    def evaluate(rows, f=f, method=method, b=b, panel=panel):
                        for r in rows:
                            r.update(family=f, method=method, design=f"{b}-{f}-{method}-{r['id']}")
                        return batch(rows, panel, "train")

                    history, best = search(f, method, seed, b, pop, gens, evaluate)
                    for q in history:
                        proposals.append(
                            dict(
                                block=b,
                                family=f,
                                method=method,
                                design=q["design"],
                                gen=q["gen"],
                                **columns(q["geometry"]),
                                **stats(q),
                                rank=q["rank"],
                                chosen=int(q is best),
                            )
                        )
                    winners.append(best)
            # Lock every method's representative before revealing any held-out scene in this block.
            lock = out / "locks" / f"{b:03}.json"
            payload = json.dumps(
                [dict(design=d["design"], **columns(d["geometry"])) for d in winners], indent=2
            )
            if lock.exists() or replay:
                check(lock.read_text() == payload, "Optimizer winner changed in replay")
            else:
                atomic(lock, payload)
            held = [scenario(seed, "replicate-test", b, j) for j in range(test_n)]
            for level in ["low", "high"]:
                for d, estimate in zip(winners, batch(winners, held, level), strict=True):
                    finals.append(
                        dict(
                            block=b,
                            family=d["family"],
                            method=d["method"],
                            level=level,
                            design=d["design"],
                            **columns(d["geometry"]),
                            train_score=d["score"],
                            train_failures=d["failures"],
                            **stats(estimate),
                        )
                    )
            print(
                f"{time.monotonic() - start:.1f}s | block {b + 1}/{blocks} | {len(runs)} calls",
                flush=True,
            )
    check(
        len(proposals) == blocks * 6 * pop * gens
        and len(runs) == blocks * 6 * (pop * gens * train_n + 2 * test_n),
        "Bad budgets",
    )
    # A verification failure must leave the original study tables available for diagnosis.
    with tempfile.TemporaryDirectory() as temp:
        for name, rows in [("proposals", proposals), ("finals", finals), ("calls", runs)]:
            target = out / (name + ".csv")
            if replay:
                generated = Path(temp) / target.name
                save(generated, rows)
                check(generated.read_bytes() == target.read_bytes(), f"Replay disagrees with {name}")
            else:
                save(target, rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    p.add_argument("--profile", choices=BUDGETS, default="smoke")
    p.add_argument("--seed", type=int, default=15012026)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument(
        "--replay", action="store_true", help="Reconstruct each search using its cached reports only"
    )
    a = p.parse_args()
    if not 1 <= a.jobs <= 256:
        p.error("Require 1..256 workers")
    run(a.output, a.profile, a.seed, a.binary.resolve(), a.jobs, a.replay)
