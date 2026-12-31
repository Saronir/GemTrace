"""v0.18. Paired budget changes and within-budget disagreement near a feasibility boundary."""

from collections import defaultdict
from statistics import mean

from .decision_core import interval, stream
from .design import CONTROLS, violation
from .engine import check
from .optical_runs import design, panel, simulate
from .run import LIMITS, STRICT

SETTINGS = {
    "smoke": {
        "blocks": 2,
        "width": 12,
        "levels": [8, 16],
        "screen": 2,
        "wlr": 512,
        "map": 16,
        "probe": 2,
    },
    "study": {
        "blocks": 12,
        "width": 16,
        "levels": [8, 128],
        "screen": 5,
        "wlr": 2048,
        "map": 32,
        "probe": 4,
    },
    "extended": {
        "blocks": 48,
        "width": 24,
        "levels": [32, 512],
        "screen": 12,
        "wlr": 8192,
        "map": 64,
        "probe": 4,
    },
}


def contrast(a, b, limits):
    x, y = int(violation(a, limits) == 0), int(violation(b, limits) == 0)
    return {
        "pass_a": x,
        "pass_b": y,
        "change": y - x,
        "flip": int(x != y),
        "gain": int(y > x),
        "loss": int(y < x),
        "extinction_change": b["extinction"] - a["extinction"],
        "crosses_extinction": int((a["extinction"] > limits[1]) != (b["extinction"] > limits[1])),
    }


def summarize(pairs):
    groups = defaultdict(list)
    for q in pairs:
        for family in [q["family"], "both"]:
            groups[family, q["light"], q["sample"], q["pair"], q["limits"]].append(q)
    out = []
    for (family, light, sample, comp, limits), rows in groups.items():
        stat = {
            "family": family,
            "light": light,
            "sample": sample,
            "pair": comp,
            "limits": limits,
            "pairs": len(rows),
        }
        for k in [
            "pass_a",
            "pass_b",
            "change",
            "flip",
            "gain",
            "loss",
            "extinction_change",
            "crosses_extinction",
        ]:
            by = defaultdict(list)
            for r in rows:
                by[r["block"]].append(r[k])
            ci = interval([mean(a) for a in by.values()])
            stat[k] = ci["mean"]
            stat[k + "_low"] = ci["low"]
            stat[k + "_high"] = ci["high"]
            stat["blocks"] = ci["n"]
        out.append(stat)
    return out


def run(s):
    p = s.settings
    spec = lambda n: (p["width"], n, p["wlr"], p["map"], p["probe"])
    low, high = p["levels"]
    calls = []
    pairs = []
    for b in range(p["blocks"]):
        scenes = panel(s.seed, "threshold", b, 3)
        pilot = []
        primary = []
        for f in CONTROLS:
            for i, scene in enumerate(scenes):
                for j in range(p["screen"] + 1):
                    x = design(stream(s.seed, "threshold-design", f, b, i, j), f)
                    if j == 0:
                        primary.append((f, x, scene, "random"))
                    else:
                        pilot.append((f, x, scene, spec(low)))
        screened = simulate(s, pilot)
        calls.extend(dict(**q, sample="screen", draw="pilot") for q in screened)
        for k in range(0, len(pilot), p["screen"]):
            closest = min(
                range(k, k + p["screen"]), key=lambda j: abs(screened[j]["extinction"] - LIMITS[1])
            )
            f, x, scene, _ = pilot[closest]
            primary.append((f, x, scene, "boundary"))
        s.seal(str(b), primary)
        batches = []
        for f, x, scene, sample in primary:
            for n in [low, high]:
                for j in range(2):
                    new = dict(scene, seed=stream(s.seed, "threshold-test", b, scene["i"], j))
                    check(new["seed"] != scene["seed"], "Pilot leakage")
                    batches.append((f, x, new, spec(n)))
        measurements = simulate(s, batches)
        for k, (f, x, scene, sample) in enumerate(primary):
            a, b2, c, d = measurements[k * 4 : k * 4 + 4]
            check(
                a["seed"] == c["seed"] and b2["seed"] == d["seed"] and a["seed"] != b2["seed"],
                "Pairing failure",
            )
            check(
                max(q["return"] for q in (a, b2, c, d)) - min(q["return"] for q in (a, b2, c, d)) < 1e-12
                and len({q["window"] for q in (a, b2, c, d)}) == 1,
                "Directional constraint changed",
            )
            calls.extend(dict(**q, sample=sample, draw=draw) for q, draw in zip((a, b2, c, d), "ABAB"))
            for key, limits in [("primary", LIMITS), ("strict", STRICT)]:
                for comp, rep, u, v in [
                    ("low-high", 0, a, c),
                    ("low-high", 1, b2, d),
                    ("low-low", 0, a, b2),
                    ("high-high", 0, c, d),
                ]:
                    pairs.append(
                        dict(
                            family=f,
                            sample=sample,
                            light=scene["light"],
                            block=scene["block"],
                            pair=comp,
                            rep=rep,
                            limits=key,
                            key_a=u["key"],
                            key_b=v["key"],
                            **contrast(u, v, limits),
                        )
                    )
        s.progress(f"block {b + 1}/{p['blocks']}")
    summary = summarize(pairs)
    s.table("calls", calls)
    s.table("pairs", pairs)
    s.table("rates", summary)
    return s.finish({"rows": summary, "strict": STRICT})
