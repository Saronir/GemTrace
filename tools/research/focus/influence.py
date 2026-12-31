"""Influence of individual paths on nonlinear estimators without clipping them."""

from collections import defaultdict
from itertools import product
from math import ceil
from statistics import mean

from ..engine import check
from ..robustness.protocol import flags
from . import transport

RAW = ()
TABLES = ("influence", "stress")

# Fixed 0.27 cases. Selected for extreme leverage, never pooled with fresh trials.
CASES = [
    ("oec-guard22", "stripboxes", 24, 64, 10, 2, 84022674292071, 3083313542640930),
    ("oec-n2", "studio", 40, 16, 25, 15.296875, 3924949137280304, 3360312271180619),
    ("oec-p008", "stripboxes", 40, 64, 25, 11.46875, 3639389537035360, 995849421051658),
]


def settings(profile):
    keys = ("name", "light", "width", "spp", "yaw", "tilt", "seed", "wave")
    return dict(
        cases=[
            dict(zip(keys, row, strict=True))
            for row in CASES[: 1 if profile == "smoke" else 3]
        ],
        dominance=0.1,
        extinction_limit=0.35,
    )


def plan(m):
    cases = m["influence"]["cases"]
    return [
        dict(
            stage="Selected stress replays",
            arcs=2 * len(cases),
            paths=2 * sum(6 * r["width"] ** 2 * r["spp"] for r in cases),
        )
    ]


def request(m, case, policy):
    name = case["name"]
    x = flags(
        m,
        name,
        case["light"],
        case["width"],
        case["spp"],
        "focus-28-replay",
        g=m["anchors"][name],
        yaw=case["yaw"],
        tilt=case["tilt"],
        grid=4 if name == "oec-guard22" else 2,
    )
    x.update(
        {
            "seed": case["seed"],
            "wavelength-seed": case["wave"],
            "roulette": policy,
            "influence": "on",
        }
    )
    return x


def summarize(m, rows):
    """Take one maximum-share pane per arc so no arc has three votes."""
    grouped = defaultdict(list)
    for r in rows:
        if r["role"] == "trial":
            grouped[r["key"]].append(r)
    by_setting = defaultdict(list)
    limit = m["influence"]["extinction_limit"]
    for g in grouped.values():
        r = max(g, key=lambda row: row["share"])
        check(len(g) == 3, "Missing pane influence")
        by_setting[r["name"], r["light"], r["arm"], r["budget"]].append((r, g))
    for (name, light, arm, budget), cells in sorted(by_setting.items()):
        selected = [r for r, g in cells]
        maxshare = sorted(r["share"] for r in selected)
        n = len(selected)
        worst = max(selected, key=lambda r: r["share"])
        yield dict(
            name=name,
            light=light,
            arm=arm,
            budget=budget,
            spp=worst["spp"],
            n=n,
            mean_share=mean(maxshare),
            p95=maxshare[ceil(0.95 * n) - 1],
            maximum=maxshare[-1],
            dominant=sum(s >= m["influence"]["dominance"] for s in maxshare),
            mean_effective=mean(r["effective_paths"] for r in selected),
            max_dark_flips=max(p["dark_flips"] for r, g in cells for p in g),
            reclassified=sum(
                any(
                    (p["extinction"] > limit) != (p["omitted_extinction"] > limit)
                    for p in g
                )
                for r, g in cells
            ),
            peak_key=worst["key"],
            peak_pane=worst["pane"],
            peak_hits=worst["hits"],
            **{
                "max_"
                + metric: max(
                    abs(p["delta_" + metric])
                    for r, g in cells
                    for p in g
                    if p["delta_" + metric] is not None
                )
                for metric in transport.METRICS
            }
        )


def run(db, t, publish):
    m = db.manifest
    t["influence"].extend(summarize(m, t["path_records"]))
    db.phase = "Selected stress replays"
    cases = list(product(m["influence"]["cases"], transport.POLICIES))
    specs = [request(m, r, arm) for r, arm in cases]
    for x, v, (case, arm) in zip(specs, db.batch(specs), cases, strict=True):
        transport.record(
            db, t, x, v, case["name"], case["light"], "stress", 0, case["spp"], arm
        )
        t["stress"].append(dict(t["path_records"][-1]))
    publish()


def validate(m, t):
    check(
        len(t["stress"]) == 2 * len(m["influence"]["cases"])
        and len(t["influence"]) * len(transport.METRICS) == len(t["transport"]),
        "Missing influence summary",
    )
    jobs = {
        r["key"] for r in t["transport_records"] if r["role"] in ("trial", "stress")
    }
    check(
        {(r["key"], r["pane"]) for r in t["path_records"]}
        == set(product(jobs, range(3)))
        and len(t["path_records"]) == len(jobs) * 3,
        "Incomplete influence data",
    )
    check(
        all(r["n"] == m["transport"]["repeats"] for r in t["influence"]),
        "Influence and transport trials differ",
    )
