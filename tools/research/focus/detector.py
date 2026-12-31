"""Equal-ray detector layouts on fixed-endpoint, fixed-shutter rocking movies.

Only numerical entry points import NumPy. Planning and the viewer stay lightweight.
"""

import math
from collections import defaultdict
from itertools import product
from statistics import mean, stdev

from ..engine import check
from ..robustness.protocol import flags

RAW = ("detector_samples", "detector_frames")
TABLES = ("detector", "detector_pairs", *RAW)
METRICS = (
    "rate_hz",
    "load",
    "duration_ms",
    "area",
    "intensity",
    "contrast",
    "brightness",
    "clipped",
    "support",
    "complete",
    "onsets",
)
METHODS = ("native", "array", "score", "binned", "saturated", "fine_saturated")
CONTRASTS = [(k, "native") for k in METHODS[1:]] + [
    ("array", "score"),
    ("fine_saturated", "binned"),
]


def settings(profile):
    side, step, repeats, rigs = {
        "smoke": (12, 2.0, 2, 1),
        "pilot": (24, 0.25, 3, 1),
        "work": (40, 1 / 64, 4, 2),
    }[profile]
    # The coarsest movie always has the same three frame centres.
    steps = [step]
    while steps[-1] < 4:
        steps.append(steps[-1] * 2)
    return dict(
        names=["oec-steep", "oec-n2"],
        lights=["studio", "stripboxes"][:rigs],
        channels={
            "native": [side, 32],
            "left": [side, 16],
            "right": [side, 16],
            "fine": [2 * side, 8],
        },
        side=side,
        spp=32,
        repeats=repeats,
        steps=steps,
        angles=[8.125 + j * step for j in range(1 + round(8 / step))],
        yaw=25.0,
        speed=8.0,
        exposure_s=1 / 256,
        threshold=2.0,
        saturation_y=4.0,
    )


def plan(m):
    cfg = m["detector"]
    arcs = (
        math.prod(len(cfg[k]) for k in ("names", "lights", "angles")) * cfg["repeats"]
    )
    cost = {k: side**2 * spp for k, (side, spp) in cfg["channels"].items()}
    check(
        cost["native"]
        == cost["left"] + cost["right"]
        == cost["fine"]
        == cfg["side"] ** 2 * cfg["spp"],
        "Unequal detector path budgets",
    )
    return [
        dict(stage=title, arcs=arcs * factor, paths=6 * arcs * cost["native"])
        for title, factor in (
            ("Native detector", 1),
            ("Twin detectors", 2),
            ("Fine detector", 1),
        )
    ]


def request(m, name, light, repeat, channel, angle):
    cfg = m["detector"]
    side, spp = cfg["channels"][channel]
    # Fix a stream over poses and designs. Keep the four acquisitions independent.
    return flags(
        m,
        name,
        light,
        side,
        spp,
        "focus-28-detector",
        repeat,
        channel,
        g=m["anchors"][name],
        tilt=angle,
        yaw=cfg["yaw"],
    )


def _capture(db, t, name, light, repeat, channel):
    import numpy as np

    m = db.manifest
    cfg = m["detector"]
    side, spp = cfg["channels"][channel]
    angles = cfg["angles"]
    y = np.full((len(angles), side, side), np.nan)
    db.phase = f"Detector · {name} · {light} · block {repeat+1} · {channel}"
    for i in range(0, len(angles), 24):
        jobs = [request(m, name, light, repeat, channel, a) for a in angles[i : i + 24]]
        for j, (x, c) in enumerate(zip(jobs, db.batch(jobs), strict=True), i):
            pane = c["panes"][2]
            check(
                pane["yaw"] == cfg["yaw"] and pane["elevation"] == 90 - angles[j],
                "Detector camera mismatch",
            )
            arc = c["arc"]
            ids = arc.panes[2][0]
            y[j].flat[arc.labels[ids, 1]] = np.maximum(0.0, c["xyz"][ids, 1])
            t["detector_frames"].append(
                dict(
                    name=name,
                    light=light,
                    repeat=repeat,
                    channel=channel,
                    side=side,
                    spp=spp,
                    angle=angles[j],
                    key=db.key(x),
                    seed=x["seed"],
                    wave_seed=x["wavelength-seed"],
                    brightness=pane["brightness"],
                )
            )
    return y


def expose(y, step, width):
    """Average a piecewise-linear film over a centered box, holding endpoints."""
    import numpy as np

    check(0 < width <= 2 * step, "Shutter extends beyond nearest fine knots")
    delta = np.diff(y, axis=0) * (width / (8 * step))
    out = y.copy()
    out[:-1] += delta
    out[1:] -= delta
    return out


def films(cfg, raw):
    """Blurred spatial quadrature, intersection of masks, then fixed exposure."""
    import numpy as np

    n = cfg["side"]
    native = raw["native"]
    check(
        native.shape == (len(cfg["angles"]), n, n)
        and raw["fine"].shape == (len(native), 2 * n, 2 * n),
        "Invalid detector film shape",
    )
    for key in ("left", "right"):
        check(
            np.array_equal(np.isfinite(native), np.isfinite(raw[key])),
            "Independent sensors require identical pixel support",
        )
    # Use all four children. Discard a coarse pixel if even one child is missing.
    dt, width = cfg["steps"][0], cfg["exposure_s"] * cfg["speed"]
    out = {k: expose(raw[k], dt, width) for k in ("native", "left", "right")}
    # An area-weighted average commutes with exposure, but clipping does not.
    # Integrate the shutter per site before the hypothetical full-well limit.
    fine = expose(raw["fine"], dt, width).reshape(len(native), n, 2, n, 2)
    out["binned"] = fine.mean(axis=(2, 4))
    out["fine_saturated"] = np.minimum(fine, cfg["saturation_y"]).mean(axis=(2, 4))
    joint = np.isfinite(out["native"]) & np.isfinite(out["binned"])
    check(joint.any(axis=(1, 2)).all(), "Empty common detector mask")
    for y in out.values():
        y[~joint] = np.nan
    out["array"] = (out["left"] + out["right"]) / 2
    # This hypothetical readout is a stress control only. Never change the baseline.
    out["saturated"] = np.minimum(out["native"], cfg["saturation_y"])
    return out


def _metrics(cfg, y, angles, clipped=0.0):
    import numpy as np
    from ..scintillation.flashes import analyze

    stats, _ = analyze(y, angles, cfg["threshold"], cfg["speed"])
    dt = (angles[-1] - angles[0]) / cfg["speed"]
    duration = stats["duration_s"]
    return dict(
        **{
            k: stats[k]
            for k in ("rate_hz", "onsets", "complete", "area", "intensity", "contrast")
        },
        load=stats["complete"] * (duration or 0.0) / dt,
        duration_ms=duration * 1000 if duration is not None else None,
        brightness=stats["mean_luminance"],
        clipped=clipped,
        support=float(np.isfinite(y).mean()),
    )


def _average_scores(a, b):
    # Missing durations stay missing unless both cameras have complete tracks.
    return {
        k: (a[k] + b[k]) / 2 if a[k] is not None and b[k] is not None else None
        for k in METRICS
    }


def _measure(cfg, movies, step):
    import numpy as np

    stride = round(step / cfg["steps"][0])
    angles = cfg["angles"][::stride]
    data = {}
    for k, y in movies.items():
        exposed = y[::stride]
        ref = {"saturated": "native", "fine_saturated": "binned"}.get(k)
        clipped = 0.0
        if ref:
            clipped = float(
                np.count_nonzero(exposed < movies[ref][::stride])
                / np.isfinite(exposed).sum()
            )
        data[k] = _metrics(cfg, exposed, angles, clipped)
    left, right = data.pop("left"), data.pop("right")
    data["score"] = _average_scores(left, right)
    for method in METHODS:
        yield dict(
            method=method,
            **data[method],
            sensors=[left, right] if method == "score" else None,
        )


def _reduce(cfg, name, light, records, variance_images):
    """One uncertainty unit is an independently seeded movie block."""
    import numpy as np

    by_key = {(r["method"], r["step"], r["repeat"]): r for r in records}
    summaries, pairs = [], []
    for step in cfg["steps"]:
        stride = round(step / cfg["steps"][0])
        rows = {
            method: sorted(
                [r for r in records if r["step"] == step and r["method"] == method],
                key=lambda r: r["repeat"],
            )
            for method in METHODS
        }
        tags = dict(name=name, light=light, step=step, repeats=cfg["repeats"])
        for method, sample in rows.items():
            fields = {}
            for k in METRICS:
                v = [r[k] for r in sample if r[k] is not None]
                fields[k] = mean(v) if v else None
                fields[k + "_sd"] = stdev(v) if len(v) > 1 else None
            # Differences are paired over whole movies, never over adjacent frames.
            for key, field in (("rate_hz", "rate_refine"), ("load", "load_refine")):
                delta = (
                    [
                        r[key] - by_key[method, 2 * step, r["repeat"]][key]
                        for r in sample
                    ]
                    if 2 * step in cfg["steps"]
                    else []
                )
                fields[field] = mean(delta) if delta else None
                fields[field + "_se"] = (
                    stdev(delta) / math.sqrt(len(delta)) if delta else None
                )
            # RMS standard deviation over matched visible pixels and frame centers.
            v = variance_images.get(method)
            sigma = float(np.sqrt(np.nanmean(v[::stride]))) if v is not None else None
            summaries.append(
                dict(
                    **tags,
                    method=method,
                    side=cfg["side"],
                    spp=cfg["spp"],
                    pixel_sd=sigma,
                    duration_blocks=sum(r["duration_ms"] is not None for r in sample),
                    **fields,
                )
            )
        for block in zip(*(rows[k] for k in METHODS), strict=True):
            native, array, score, binned, saturated, fine_saturated = block
            check(
                len({r["support"] for r in block}) == 1
                and math.isclose(
                    array["brightness"], score["brightness"], abs_tol=1e-12
                )
                and saturated["brightness"] <= native["brightness"] + 1e-12
                and fine_saturated["brightness"] <= binned["brightness"] + 1e-12,
                "Detector linear averaging or shared support mismatch",
            )
        for method, ref in CONTRASTS:
            stats = {}
            for k, prefix in (
                ("rate_hz", "rate"),
                ("load", "load"),
                ("brightness", "brightness"),
            ):
                d = [a[k] - b[k] for a, b in zip(rows[method], rows[ref], strict=True)]
                stats[prefix + "_delta"] = mean(d)
                stats[prefix + "_se"] = stdev(d) / math.sqrt(len(d))
            pairs.append(dict(**tags, method=method, reference=ref, **stats))
    return summaries, pairs


def run(db, t, publish):
    import numpy as np

    cfg = db.manifest["detector"]
    for name, light in product(cfg["names"], cfg["lights"]):
        records = []
        running, m2 = {}, {}
        for repeat in range(cfg["repeats"]):
            movies = films(
                cfg,
                {k: _capture(db, t, name, light, repeat, k) for k in cfg["channels"]},
            )
            # Online variance keeps only one block and its running moments in memory.
            for k in METHODS:
                if k == "score":
                    continue
                y = movies[k]
                if not repeat:
                    running[k], m2[k] = y.copy(), np.zeros_like(y)
                else:
                    check(
                        np.array_equal(np.isfinite(y), np.isfinite(running[k])),
                        "Support changed across detector blocks",
                    )
                    d = y - running[k]
                    running[k] += d / (repeat + 1)
                    m2[k] += d * (y - running[k])
            for step in cfg["steps"]:
                for row in _measure(cfg, movies, step):
                    records.append(
                        dict(name=name, light=light, step=step, repeat=repeat, **row)
                    )
            del movies
        variance = {k: v / (cfg["repeats"] - 1) for k, v in m2.items()}
        summaries, pairs = _reduce(cfg, name, light, records, variance)
        t["detector_samples"].extend(records)
        t["detector"].extend(summaries)
        t["detector_pairs"].extend(pairs)
        publish()


def validate(m, t):
    cfg = m["detector"]
    cells = list(product(cfg["names"], cfg["lights"]))
    repeats = range(cfg["repeats"])
    valid_frames = set(product(cells, repeats, cfg["channels"], cfg["angles"]))
    keys = set()
    seeds = defaultdict(set)
    for r in t["detector_frames"]:
        coord = ((r["name"], r["light"]), r["repeat"], r["channel"], r["angle"])
        check(
            coord in valid_frames and r["key"] not in keys, "Unexpected detector frame"
        )
        valid_frames.remove(coord)
        keys.add(r["key"])
        check(
            [r["side"], r["spp"]] == cfg["channels"][r["channel"]],
            "Detector budget mismatch",
        )
        seeds[r["light"], r["repeat"], r["channel"]].add((r["seed"], r["wave_seed"]))
    check(not valid_frames, "Missing detector frames")
    check(
        all(len(v) == 1 for v in seeds.values())
        and len({next(iter(v)) for v in seeds.values()}) == len(seeds),
        "Detector stream collision",
    )
    grouped = defaultdict(list)
    expected = set(product(cells, repeats, cfg["steps"], METHODS))
    seconds = (cfg["angles"][-1] - cfg["angles"][0]) / cfg["speed"]
    for r in t["detector_samples"]:
        cell = (r["name"], r["light"])
        k = (cell, r["repeat"], r["step"], r["method"])
        check(k in expected, "Unexpected detector sample")
        expected.remove(k)
        grouped[cell].append(r)
        check(
            r["rate_hz"] == r["onsets"] / seconds
            and 0 < r["support"] <= 1
            and 0 <= r["clipped"] <= 1
            and (r["clipped"] == 0 or r["method"] in ("saturated", "fine_saturated")),
            "Invalid detector sample",
        )
        if r["method"] == "score":
            scores = _average_scores(*r["sensors"])
            check(
                all(r[k] == v for k, v in scores.items()),
                "Separate detector scores changed",
            )
        else:
            check(
                (r["complete"] == 0) == (r["duration_ms"] is None)
                and math.isclose(
                    r["load"],
                    r["complete"] * (r["duration_ms"] or 0.0) / 1000 / seconds,
                ),
                "Inconsistent complete duration",
            )
    check(not expected, "Missing detector samples")
    rows = []
    pairs = []
    for cell in cells:
        reduced, contrasts = _reduce(cfg, *cell, grouped[cell], {})
        rows.extend(reduced)
        pairs.extend(contrasts)
    check(
        len(rows) == len(t["detector"]) and pairs == t["detector_pairs"],
        "Detector contrasts differ",
    )
    for row, actual in zip(rows, t["detector"], strict=True):
        # Pixel SD is reconstructed from the retained films during full replay.
        sd = actual["pixel_sd"]
        check(
            (sd is None if row["method"] == "score" else math.isfinite(sd) and sd >= 0)
            and dict(actual, pixel_sd=None) == row,
            "Detector summary mismatch",
        )
