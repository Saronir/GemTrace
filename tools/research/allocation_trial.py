"""v0.21. Equal-path confirmation of a fixed slate with uniform, random and adaptive allocation."""

from random import Random
from statistics import mean

import numpy as np

from .convergence import get_record, record_path
from .decision_core import stream
from .design import CONTROLS, aggregate, preference, utility
from .engine import arguments, check
from .estimators import Arc, decode
from .front_audit import independent
from .optical_runs import design, evaluate, panel
from .run import LIMITS, columns, stats
from .search_trial import summarize

POLICIES = ("uniform", "random", "adaptive")
SETTINGS = {
    "smoke": {
        "blocks": 2,
        "count": 4,
        "width": 12,
        "unit": 8,
        "train": 3,
        "test": 3,
        "audit": 32,
        "wlr": 512,
        "map": 16,
        "probe": 2,
    },
    "study": {
        "blocks": 8,
        "count": 12,
        "width": 12,
        "unit": 8,
        "train": 3,
        "test": 6,
        "audit": 128,
        "wlr": 1024,
        "map": 24,
        "probe": 2,
    },
    "extended": {
        "blocks": 32,
        "count": 48,
        "width": 24,
        "unit": 32,
        "train": 6,
        "test": 24,
        "audit": 512,
        "wlr": 8192,
        "map": 64,
        "probe": 4,
    },
}


def choose(values, seed, unit):
    """Prioritize uncertain constraints and close utility contests. No test outcomes enter here."""
    n = len(values)
    check(
        n >= 2 and n % 2 == 0 and unit > 0 and unit % 8 == 0,
        "Require even slate and whole wavelength packets",
    )
    scores = [mean(q["score"] for q in pilots) for pilots in values]
    best = max(scores)
    priority = []
    for pilots, score in zip(values, scores, strict=True):
        check(len(pilots) == 2, "Need two independent pilots")
        a, b = pilots
        near = sum(
            (
                x["return"] >= LIMITS[0]
                and x["window"] <= LIMITS[2]
                and abs((x["extinction"] + y["extinction"]) / 2 - LIMITS[1])
                <= 0.02 + abs(x["extinction"] - y["extinction"]) / 2
            )
            for x, y in zip(a["scenes"], b["scenes"], strict=True)
        )
        uncertainty = 0.002 + abs(a["score"] - b["score"]) / 2
        contest = uncertainty / (uncertainty + best - score)
        priority.append(near + contest)
    adaptive = set(sorted(range(n), key=lambda i: (-priority[i], i))[: n // 2])
    random = set(Random(seed).sample(range(n), n // 2))
    allocations = {"uniform": [2 * unit] * n}
    for method, picks in [("random", random), ("adaptive", adaptive)]:
        allocations[method] = [unit * (3 if i in picks else 1) for i in range(n)]
    check(all(sum(v) == 2 * unit * n for v in allocations.values()), "Unequal confirmation cost")
    return allocations, priority


def mix(entries):
    """Average camera fields by ray count and WLR by its separate fixed sample count."""
    a = entries[0]["arc"]
    check(
        all(
            np.array_equal(a.labels, e["arc"].labels) and e["scene"] == entries[0]["scene"]
            for e in entries
        ),
        "Mixed physical inputs",
    )
    weights = [e["spp"] for e in entries]
    fields = np.average(np.stack([e["field"] for e in entries]), weights=weights, axis=0)
    optical = a.evaluate(fields)[0]
    for k in ["spread", "return", "window"]:
        check(
            max(e["metrics"][k] for e in entries) - min(e["metrics"][k] for e in entries) < 1e-11,
            "Directional optics changed",
        )
        optical[k] = entries[0]["metrics"][k]
    optical["wlr"] = mean(e["metrics"]["wlr"] for e in entries)
    optical["score"] = utility([optical[k] for k in ["wlr", "spread", "fire", "motion"]])
    return optical


def run(s):
    p = s.settings
    unit = p["unit"]

    def spec(n):
        return (p["width"], n, p["wlr"], p["map"], p["probe"])

    details = []
    selections = []
    audit_calls = []
    plan = []
    for b in range(p["blocks"]):
        train = panel(s.seed, "allocation-train", b, p["train"])
        held = panel(s.seed, "allocation-held", b, p["test"])
        seeds = [
            [stream(s.seed, "allocation-camera", b, i, t) for i in range(len(train))] for t in range(3)
        ]
        independent(held, *[[{"seed": v} for v in series] for series in seeds])
        for f in CONTROLS:
            slate = [
                {"id": j, "geometry": design(stream(s.seed, "allocation-x", b, f, j), f)}
                for j in range(p["count"])
            ]

            def acquire(job, slate=slate, f=f, b=b, train=train, seeds=seeds):
                j, i, t, n = job
                scene = train[i]
                flags = arguments(f, slate[j]["geometry"], spec(n), dict(scene, seed=seeds[t][i]))
                flags.update(
                    {"signals": "on", "wavelength-seed": stream(s.seed, "allocation-wave", b, i, t)}
                )
                m, d, txt = get_record(s.root, s.cfg, flags, s.binary)
                labels, field = decode(txt)
                arc = Arc(labels, p["width"])
                scores, _ = arc.evaluate(field, d["performance"]["rocking"]["panes"])
                check(
                    all(abs(scores[k] - m[k]) < 3e-11 for k in scores),
                    "XYZ disagrees with native estimates",
                )
                return {
                    "scene": (f, b, j, i),
                    "arc": arc,
                    "field": field,
                    "metrics": m,
                    "spp": n,
                    "raw": record_path(s.root, flags).name,
                    "seconds": d["performance"]["seconds"],
                }

            def load(jobs, acquire=acquire):
                return dict(zip(jobs, s.new_pool.map(acquire, jobs), strict=True))

            fields = load(
                [(d["id"], i, t, unit) for d in slate for i in range(len(train)) for t in range(2)]
            )
            pilots = []
            for d in slate:
                both = []
                for t in (0, 1):
                    estimates = [fields[d["id"], i, t, unit]["metrics"] for i in range(len(train))]
                    both.append(dict(scenes=estimates, **aggregate(estimates, LIMITS)))
                pilots.append(both)
            allocation, priority = choose(pilots, stream(s.seed, "allocation-random", f, b), unit)
            s.seal(f"plan-{f}-{b}", {"slate": slate, "priority": priority, "allocation": allocation})
            extra = sorted(
                {
                    (j, i, 2, n)
                    for ns in allocation.values()
                    for j, n in enumerate(ns)
                    for i in range(len(train))
                }
            )
            fields.update(load(extra))
            winners = []
            for method, ns in allocation.items():
                ranked = []
                paths = 0
                seconds = 0.0
                for d, n in zip(slate, ns, strict=True):
                    j = d["id"]
                    observations = []
                    for i in range(len(train)):
                        records = [fields[j, i, 0, unit], fields[j, i, 1, unit], fields[j, i, 2, n]]
                        pooled = mix(records)
                        observations.append(pooled)
                        for t, r in enumerate(records):
                            m = r["metrics"]
                            s.add(r["raw"], m["paths"], m["closure"], m["residual"], r["seconds"])
                            paths += m["paths"]
                            seconds += r["seconds"]
                            details.append(
                                {
                                    "family": f,
                                    "block": b,
                                    "design": j,
                                    "policy": method,
                                    "scene": i,
                                    "draw": t,
                                    "raw": r["raw"],
                                    "spp": r["spp"],
                                    "paths": m["paths"],
                                    "seconds": r["seconds"],
                                }
                            )
                    q = dict(**d, **aggregate(observations, LIMITS))
                    ranked.append(q)
                    plan.append(
                        dict(
                            family=f,
                            block=b,
                            policy=method,
                            design=j,
                            extra=n,
                            priority=priority[j],
                            **columns(d["geometry"]),
                            **stats(q),
                        )
                    )
                check(
                    paths == 6 * p["width"] ** 2 * 4 * unit * p["count"] * p["train"],
                    "Pilot or confirmation budget mismatch",
                )
                pick = min(ranked, key=preference)
                winners.append(
                    {
                        "policy": method,
                        "id": pick["id"],
                        "geometry": pick["geometry"],
                        "train_score": pick["score"],
                        "seconds": seconds,
                        "train_paths": paths,
                    }
                )
            s.seal(f"winners-{f}-{b}", winners)
            result = evaluate(s, f, winners, held, spec(p["audit"]), audit_calls, phase="held")
            initial = result[0]
            for winner, h in zip(winners, result, strict=True):
                method = winner["policy"]
                row = dict(
                    family=f,
                    block=b,
                    method=method,
                    selected=winner["id"],
                    **columns(winner["geometry"]),
                    changed=int(winner["id"] != winners[0]["id"]),
                    train_score=winner["train_score"],
                    train_paths=winner["train_paths"],
                    seconds=winner["seconds"],
                    pass_rate=1 - h["failures"] / h["n"],
                    delta_pass=(initial["failures"] - h["failures"]) / h["n"],
                    delta_score=h["score"] - initial["score"],
                    **stats(h),
                )
                selections.append(row)
        s.progress(f"block {b + 1}/{p['blocks']}")
    s.table("calls", details)
    s.table("allocations", plan)
    s.table("held", audit_calls)
    s.table("results", selections)
    rows = summarize(
        selections,
        [
            "pass_rate",
            "score",
            "changed",
            "violation",
            "delta_score",
            "delta_pass",
            "train_paths",
            "seconds",
        ],
    )
    return s.finish({"rows": rows, "blocks": selections})
