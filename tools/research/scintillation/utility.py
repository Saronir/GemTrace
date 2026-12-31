"""Reweight the same simulated cuts, optionally replacing motion by flash activity."""

from collections import Counter, defaultdict
from itertools import product
from math import fsum, isfinite
from statistics import mean

from ..design import OBJECTIVES, SCALES
from ..engine import check
from ..stability.decisions import weight_grid

WEIGHTS = tuple(w for kind, w in weight_grid(8) if kind == "simplex")
EQUAL = (0.25,) * 4
MODES = ("motion", "flash")


def activity(row):
    """Dimensionless one-degree onset index. Duration may be censored."""
    f = row["frequency"]
    check(isfinite(f) and f >= 0, "Invalid flash onset frequency")
    if not f:
        return 0.0
    a, peak, contrast = (row[k] for k in ("area", "intensity", "contrast"))
    check(
        all(x is not None and isfinite(x) and x >= 0 for x in (a, peak, contrast))
        and a <= 1
        and contrast <= 1,
        "Invalid flash area, relative peak or temporal contrast",
    )
    return f * a * peak * contrast


def _panel(names, flashes):
    check(names and flashes, "Need cuts and flash measurements")
    steps = {x["step"] for x in flashes}
    check(all(isfinite(x) and x > 0 for x in steps), "Invalid angular step")
    finest = min(steps)
    thresholds = sorted({x["threshold"] for x in flashes})
    lights = sorted({x["light"] for x in flashes})
    repeats = sorted({x.get("repeat", 0) for x in flashes})
    values = {}
    for x in flashes:
        if x["step"] != finest:
            continue
        key = x["name"], x["threshold"], x["light"], x.get("repeat", 0)
        check(key not in values, "Duplicate finest-step flash cell")
        values[key] = activity(x)
    check(
        set(values) == set(product(names, thresholds, lights, repeats)),
        "Incomplete matched finest-step flash panel",
    )
    for threshold in thresholds:
        yield threshold, {
            name: mean(
                mean(values[name, threshold, light, r] for r in repeats)
                for light in lights
            )
            for name in names
        }


def _ranks(components, weights):
    scores = {
        name: fsum(w * x for w, x in zip(weights, v, strict=True))
        for name, v in components.items()
    }
    # Quantization makes ties transitive. Save unrounded utility for analysis.
    keys = {k: round(v, 12) for k, v in scores.items()}
    ranks = {k: 1 + sum(y > x for y in keys.values()) for k, x in keys.items()}
    return scores, ranks


def sensitivity(objectives, flashes):
    """Return every threshold × definition × weight × cut, with shared tie credit."""
    names = sorted(objectives)
    for v in objectives.values():
        check(
            len(v) == 4 and all(isfinite(x) and x >= 0 for x in v),
            "Expected four nonnegative optical objectives",
        )
    rows = []
    for threshold, index in _panel(names, flashes):
        for mode in MODES:
            components = {}
            for name in names:
                v = list(objectives[name])
                if mode == "flash":
                    v[3] = index[name]
                components[name] = [x / (x + s) for x, s in zip(v, SCALES, strict=True)]
            _, ref = _ranks(components, EQUAL)
            for weights in WEIGHTS:
                priority = "equal" if weights == EQUAL else "mixed"
                if 1 in weights:
                    priority = (*OBJECTIVES[:3], mode)[weights.index(1)]
                scores, ranks = _ranks(components, weights)
                counts = Counter(ranks.values())
                for name in names:
                    rank = ranks[name]
                    flips = sum(
                        (rank - ranks[other]) * (ref[name] - ref[other]) < 0
                        for other in names
                    )
                    rows.append(
                        dict(
                            name=name,
                            threshold=threshold,
                            mode=mode,
                            weights=weights,
                            priority=priority,
                            score=scores[name],
                            rank=rank,
                            winner=rank == 1,
                            credit=1 / counts[1] if rank == 1 else 0.0,
                            tied=counts[rank] > 1,
                            rank_change=rank - ref[name],
                            flips=flips,
                            comparisons=len(names) - 1,
                            flash_score=index[name] / (index[name] + SCALES[3]),
                        )
                    )
    return rows


def summarize(rows):
    """Compact viewer rows, preserving equal weights and all four vertices."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["threshold"], row["mode"], row["name"]].append(row)
    summaries = []
    for (threshold, mode, name), group in sorted(groups.items()):
        check(
            len(group) == len(WEIGHTS)
            and {tuple(x["weights"]) for x in group} == set(WEIGHTS),
            "Missing or duplicate utility weights",
        )
        priorities = {x["priority"]: x for x in group}
        equal = priorities["equal"]
        axes = [priorities[k] for k in (*OBJECTIVES[:3], mode)]
        ranks = [x["rank"] for x in group]
        summaries.append(
            dict(
                name=name,
                threshold=threshold,
                mode=mode,
                weights=len(group),
                share=mean(x["credit"] for x in group),
                wins=sum(x["winner"] and not x["tied"] for x in group),
                ties=sum(x["winner"] and x["tied"] for x in group),
                equal_rank=equal["rank"],
                equal_score=equal["score"],
                mean_rank=mean(ranks),
                best_rank=min(ranks),
                worst_rank=max(ranks),
                rank_changes=sum(x["rank_change"] != 0 for x in group),
                flips=sum(x["flips"] for x in group),
                comparisons=sum(x["comparisons"] for x in group),
                priority_ranks=[x["rank"] for x in axes],
                priority_scores=[x["score"] for x in axes],
                flash_score=equal["flash_score"],
            )
        )
    return summaries
