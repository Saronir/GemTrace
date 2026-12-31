"""v0.17. Compare one long trace with four independent shorter traces at equal ray cost."""

from collections import defaultdict
from statistics import mean

import numpy as np

from .decision_core import interval, stream
from .design import CONTROLS, LIGHTS
from .engine import check
from .estimators import METRICS, Arc, decode
from .refinement import record, record_path, task

SETTINGS = {
    "smoke": {"width": 12, "levels": [8], "blocks": 2, "reference": 64, "references": 2},
    "study": {"width": 24, "levels": [32, 128], "blocks": 6, "reference": 2048, "references": 4},
    "extended": {
        "width": 48,
        "levels": [32, 128, 512],
        "blocks": 24,
        "reference": 8192,
        "references": 8,
    },
}


def jobs(s):
    p = s.settings
    cfg = {"master": s.seed, "cases": CONTROLS, "yaw": 25, "tilt": 8, "probe": 2}

    def items(role, block, level, arm, n):
        for light in LIGHTS:
            for f in CONTROLS:
                key = stream(s.seed, "estimators", role, block, level, arm)
                meta, flags = task(cfg, f, light, key, p["width"], n, 3)
                yield {**meta, "role": role, "block": block, "level": level, "arm": arm}, flags

    for i in range(p["blocks"]):
        for level in p["levels"]:
            for j in range(4):
                yield from items("short", i, level, j, level)
            yield from items("long", i, level, 0, level * 4)
    for i in range(p["references"]):
        yield from items("reference", i, 0, 0, p["reference"])


def acquire(s):
    def trace(item):
        meta, flags = item
        stats, _, _ = record(s.root, s.cfg, flags, s.binary)
        return {**meta, **stats, "raw": record_path(s.root, flags).name}

    tasks = list(jobs(s))
    rows = []
    for i, row in enumerate(s.new_pool.map(trace, tasks), 1):
        s.add(row["raw"], row["paths"], row["closure"], row["residual"], row["seconds"])
        rows.append(row)
        if i % 24 == 0:
            s.progress(f"{i}/{len(tasks)}")
    check(len(s.stats) == len(tasks), "Duplicate estimator input")
    s.table("calls", rows)
    return rows


def estimators(arc, fields):
    """Balance four independent fields, preserving pose, mask and channel identity."""
    full = arc.evaluate(fields.mean(axis=0))[0]
    singles = [arc.evaluate(x)[0] for x in fields]
    halves = [arc.evaluate(part.mean(axis=0))[0] for part in np.split(fields, 2)]
    raw = {k: mean(q[k] for q in singles) for k in METRICS}
    corrected = {k: 2 * full[k] - mean(q[k] for q in halves) for k in METRICS}
    return {"average": raw, "pool": full, "corrected": corrected}


def threshold_band(arc, image):
    """Fraction within two percent of the pane mean around the 10% extinction boundary."""
    proportions = []
    for ids, _, _ in arc.panes:
        y = np.maximum(0, image[ids, 1])
        proportions.append(float(np.mean(np.abs(y - 0.1 * y.mean()) <= 0.02 * y.mean())))
    return mean(proportions)


def run(s):
    indexed = acquire(s)
    cases = defaultdict(dict)
    worst = 0
    for row, (_, flags) in zip(indexed, jobs(s), strict=True):
        _, d, txt = record(s.root, s.cfg, flags)
        labels, field = decode(txt)
        panel = cases[row["family"], row["light"]]
        if "arc" not in panel:
            panel["arc"] = Arc(labels, row["side"])
        arc = panel["arc"]
        check(np.array_equal(labels, arc.labels), "Pixel mask changed")
        native = d["performance"]["rocking"]["panes"]
        _, views = arc.evaluate(field, native)
        worst = max(worst, max(abs(v - native[j][k]) for j, p in enumerate(views) for k, v in p.items()))
        panel[row["role"], row["level"], row["block"], row["arm"]] = field, row["seconds"]
    details = []
    summary = []
    diagnostics = []
    for (f, l), panel in cases.items():
        arc = panel["arc"]
        refs = np.array([panel["reference", 0, i, 0][0] for i in range(s.settings["references"])])
        baseline = arc.evaluate(refs.mean(axis=0))[0]
        split = [arc.evaluate(x.mean(axis=0))[0] for x in np.split(refs, 2)]
        for level in s.settings["levels"]:
            values = defaultdict(list)
            for b in range(s.settings["blocks"]):
                short = [panel["short", level, b, j] for j in range(4)]
                fields = np.array([x[0] for x in short])
                long, t = panel["long", level, b, 0]
                est = estimators(arc, fields)
                est["long"] = arc.evaluate(long)[0]
                base = {"family": f, "light": l, "spp": 4 * level, "block": b}
                diagnostics.append(
                    dict(
                        **base,
                        stationary=arc.null(fields[0], fields[1])["stationary"],
                        stationary_pool=arc.null(fields[:2].mean(axis=0), fields[2:].mean(axis=0))[
                            "stationary"
                        ],
                        threshold_pool=threshold_band(arc, fields.mean(axis=0)),
                        threshold_long=threshold_band(arc, long),
                    )
                )
                check(
                    abs(est["average"]["brightness"] - est["pool"]["brightness"]) < 1e-12,
                    "Linearity control failed",
                )
                for method, q in est.items():
                    elapsed = t if method == "long" else sum(i[1] for i in short)
                    details.append(dict(**base, method=method, seconds=elapsed, **q))
                    for metric in METRICS:
                        values[metric, method].append((q[metric], elapsed))
            for (metric, method), pairs in values.items():
                y, elapsed = np.array(pairs).T
                err = y - baseline[metric]
                sd = interval(err)
                comparator = np.array(values[metric, "long"])[:, 0] - baseline[metric]
                risk = interval(err**2 - comparator**2)
                summary.append(
                    {
                        "family": f,
                        "light": l,
                        "metric": metric,
                        "spp": level * 4,
                        "method": method,
                        "value": float(y.mean()),
                        "reference": baseline[metric],
                        "ref_a": split[0][metric],
                        "ref_b": split[1][metric],
                        "bias": sd["mean"],
                        "low": sd["low"],
                        "high": sd["high"],
                        "sd": sd["sd"],
                        "rmse": float(np.sqrt(np.mean(err**2))),
                        "mse_change": risk["mean"],
                        "mse_low": risk["low"],
                        "mse_high": risk["high"],
                        "outside": int(
                            ((y < 0) | (y > 1 if metric in ("motion", "extinction") else False)).sum()
                        ),
                        "seconds": float(elapsed.mean()),
                    }
                )
    s.table("trials", details)
    s.table("errors", summary)
    s.table("controls", diagnostics)
    return s.finish({"rows": summary, "worst": worst, "controls": diagnostics})
