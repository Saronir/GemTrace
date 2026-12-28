"""Independent fidelity ladder for the locked designs. Stream each level to disk."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations, pairwise
from pathlib import Path

import numpy as np
from scipy.stats import kendalltau

from .analyze import array, close, lower, paired, read
from .design import (
    CONTROLS,
    NAMES,
    OBJECTIVES,
    manufacture,
    scenario,
    utility,
    violation,
)
from .engine import arguments, atomic, check, digest, trace
from .run import columns, save


def confirm(out, binary, n, jobs):
    root = out / "confirm"
    cfg = json.loads((out / "manifest.json").read_text())
    finalists = json.loads((out / "locked.json").read_text())
    keys = [q["design"] for q in finalists]
    levels = ["screen", "audit", "spp128", "dense"]
    scenes = [scenario(cfg["seed"], "confirm", 0, i) for i in range(n)]
    if binary:
        check(digest(binary.read_bytes()) == cfg["binary"], "Binary mismatch")
        contract = json.dumps(
            {"lock": finalists, "n": n, "levels": levels, "config": cfg}, sort_keys=True
        )
        if (root / "protocol.json").exists():
            check((root / "protocol.json").read_text() == contract, "Confirmation mismatch")
        atomic(root / "protocol.json", contract)

        def simulate(job):
            scene, design, level = job
            g = tuple(design[k] for k in NAMES)
            res = trace(
                binary, cfg["binary"], out / "cache", design["family"], g, cfg["levels"][level], scene
            )
            v = res["metrics"]
            return dict(
                design=design["design"],
                level=level,
                **{k: x for k, x in scene.items() if k != "offsets"},
                **columns(res["actual"], "made_"),
                **v,
                violation=violation(v, cfg["limits"]),
                key=res["key"],
            )

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            for level in levels:
                rows = list(pool.map(simulate, [(s, d, level) for s in scenes for d in finalists]))
                save(root / (level + ".csv"), rows)
                print(level, len(rows), flush=True)
    contract = json.loads((root / "protocol.json").read_text())
    check(
        contract["n"] == n and contract["lock"] == finalists and contract["config"] == cfg,
        "Wrong confirmation protocol",
    )
    g = {}
    for level in levels:
        rows = list(read(root / (level + ".csv")))
        check(len(rows) == len(keys) * n, "Incomplete level")
        for d in keys:
            v = [r for r in rows if r["design"] == d]
            for r, s in zip(v, scenes, strict=True):
                check(
                    r["level"] == level
                    and r["light"] == s["light"]
                    and all(close(r[k], s[k]) for k in ("seed", "yaw", "rotation", "observer", "i")),
                    "Scene mismatch",
                )
                design = next(u for u in finalists if u["design"] == d)
                geom = tuple(design[k] for k in NAMES)
                spec = cfg["levels"][level]
                flags = arguments(design["family"], geom, spec, s)
                check(
                    r["key"] == digest(json.dumps([cfg["binary"], flags], sort_keys=True).encode()),
                    "Input mismatch",
                )
                check(
                    all(
                        close(r["made_" + k], val)
                        for k, val in zip(NAMES, manufacture(geom, s), strict=True)
                    ),
                    "Bad perturbation",
                )
                check(close(r["score"], utility(tuple(float(r[k]) for k in OBJECTIVES))), "Bad utility")
                check(
                    close(
                        r["violation"],
                        violation(
                            {k: float(r[k]) for k in ("return", "extinction", "window")}, cfg["limits"]
                        ),
                    ),
                    "Bad constraint",
                )
                check(
                    int(r["paths"]) == 6 * spec[0] ** 2 * spec[1] and 0 <= float(r["closure"]) < 1e-9,
                    "Invalid path accounting",
                )
            g[level, d] = v
    metrics = (*OBJECTIVES, "score", "return", "window", "extinction")
    summary = []
    pairs = []
    regret = []
    rng = np.random.default_rng(60214)
    draws = rng.integers(n, size=(10000, n))
    for l in levels:
        for d in keys:
            r = g[l, d]
            p = int(np.sum(array(r, "violation") == 0))
            summary.append(
                dict(
                    level=l,
                    design=d,
                    n=n,
                    success=p,
                    lower=lower(p, n, 0.05 / len(keys)),
                    **{k: float(array(r, k).mean()) for k in metrics},
                )
            )
        for a, b in combinations(keys, 2):
            pairs.append(
                dict(
                    level=l,
                    a=a,
                    b=b,
                    n=n,
                    **paired(array(g[l, a], "score"), array(g[l, b], "score"), draws),
                )
            )
        if l == "dense":
            continue
        for f in (*CONTROLS, "both"):
            names = [d for d in keys if f == "both" or d.startswith(f + "-")]
            x, y = [np.column_stack([array(g[v, d], "score") for d in names]) for v in [l, "dense"]]
            a, b = int(x.mean(0).argmax()), int(y.mean(0).argmax())
            # Repeated splits keep fidelity selection and utility loss evaluation separate.
            split = n // 2
            gaps = []
            for _ in range(1000):
                perm = rng.permutation(n)
                lo, hi = [z[perm[:split]].mean(0).argmax() for z in (x, y)]
                test = y[perm[split:]]
                gaps.append(float((test[:, hi] - test[:, lo]).mean()))
            tau = float(kendalltau(x.mean(0), y.mean(0)).statistic)
            regret.append(
                {
                    "level": l,
                    "family": f,
                    "n": n,
                    "selected": names[a],
                    "reference": names[b],
                    "kendall": tau if np.isfinite(tau) else None,
                    "loss": float(y[:, b].mean() - y[:, a].mean()),
                    "split_mean": float(np.mean(gaps)),
                    "split_q05": float(np.quantile(gaps, 0.05)),
                    "split_q95": float(np.quantile(gaps, 0.95)),
                }
            )
    effects = []
    for a, b in pairwise(levels):
        for k in metrics:
            # Each row is a scene with the same eight designs at both resolutions.
            x, y = [np.mean([array(g[level, d], k) for d in keys], axis=0) for level in (a, b)]
            if a == "audit" and k in ("wlr", "spread", "return", "window"):
                check(np.array_equal(x, y), "Non-spectral response changed in fixed-resolution replay")
            effects.append(
                dict(
                    start=a,
                    end=b,
                    metric=k,
                    n=n,
                    start_mean=x.mean(),
                    end_mean=y.mean(),
                    **paired(y, x, draws),
                )
            )
    save(root / "effects.csv", effects)
    save(root / "means.csv", summary)
    save(root / "contrasts.csv", pairs)
    save(root / "regret.csv", regret)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    p.add_argument("--n", type=int, default=24)
    p.add_argument("--read-only", action="store_true")
    a = p.parse_args()
    if a.n < 2 or a.jobs < 1:
        p.error("Require at least two scenarios and one worker")
    confirm(a.data, None if a.read_only else a.binary.resolve(), a.n, a.jobs)
