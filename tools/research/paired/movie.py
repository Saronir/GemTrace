"""Frozen-cut motion experiment with matched arcs, shutter and threshold controls."""

import math
from itertools import product
from statistics import mean, stdev

from ..engine import check
from ..focus.detector import expose
from ..robustness.protocol import flags

RAW = ("movie_samples", "movie_frames", "movie_controls")
TABLES = ("movie", "movie_pairs", *RAW)
METRICS = ("load", "rate_hz", "duration_ms", "brightness")
PRIMARY = 2.0


def settings(profile):
    side, step, repeats, rigs = {
        "smoke": (12, 1.25, 2, 1),
        "pilot": (20, 1 / 8, 3, 1),
        "overnight": (32, 1 / 64, 6, 2),
    }[profile]
    n = round(7.5 / step)
    steps = [step]
    while n % 2 == 0:
        steps.append(steps[-1] * 2)
        n //= 2
    angles = {
        domain: [first + i * step for i in range(round(7.5 / step) + 1)]
        for domain, first in (("inside", 0.25), ("stress", 8.625))
    }
    return dict(
        names=["oec-steep", "oec-n2"],
        lights=["studio", "stripboxes"][:rigs],
        methods=["standard", "keep-tir", "binned"],
        domains=list(angles),
        channels={
            "standard": [side, 32],
            "keep-tir": [side, 32],
            "binned": [side * 2, 8],
        },
        angles=angles,
        side=side,
        repeats=repeats,
        steps=steps,
        thresholds=[PRIMARY, 1.5, 2.5],
        speed=8.0,
        exposure_s=1 / 256,
        yaw=25.0,
    )


def plan(m):
    c = m["movie"]
    arcs = (
        len(c["names"])
        * len(c["lights"])
        * c["repeats"]
        * sum(map(len, c["angles"].values()))
    )
    check(
        all(
            side**2 * spp == c["side"] ** 2 * 32 for side, spp in c["channels"].values()
        ),
        "Unequal movie path budgets",
    )
    for angles in c["angles"].values():
        check(
            all(
                angles[:: round(step / c["steps"][0])][-1] == angles[-1]
                for step in c["steps"]
            ),
            "Movie endpoints changed",
        )
    return [
        dict(stage="Movie · " + method, arcs=arcs, paths=6 * arcs * c["side"] ** 2 * 32)
        for method in c["methods"]
    ]


def request(m, name, domain, light, repeat, method, angle):
    c = m["movie"]
    side, spp = c["channels"][method]
    # The native transport policies share seeds, while the finer sensor has an
    # independent stream. Keep paired seeds over poses and designs, per block.
    x = flags(
        m,
        name,
        light,
        side,
        spp,
        "paired-29-movie",
        domain,
        repeat,
        "fine" if method == "binned" else "native",
        g=m["anchors"][name],
        tilt=angle,
        yaw=c["yaw"],
    )
    return dict(x, roulette="standard" if method == "standard" else "keep-tir")


def _capture(db, t, name, domain, light, repeat, method):
    import numpy as np

    c = db.manifest["movie"]
    angles = c["angles"][domain]
    side, spp = c["channels"][method]
    y = np.full((len(angles), side, side), np.nan)
    db.phase = f"Movie · {domain} · {name} · {light} · block {repeat+1} · {method}"
    for i in range(0, len(angles), 24):
        jobs = [
            request(db.manifest, name, domain, light, repeat, method, a)
            for a in angles[i : i + 24]
        ]
        for j, (x, v) in enumerate(zip(jobs, db.batch(jobs), strict=True), i):
            pane = v["panes"][2]
            check(
                pane["yaw"] == c["yaw"] and pane["elevation"] == 90 - angles[j],
                "Movie camera mismatch",
            )
            arc = v["arc"]
            ids = arc.panes[2][0]
            y[j].flat[arc.labels[ids, 1]] = np.maximum(0.0, v["xyz"][ids, 1])
            t["movie_frames"].append(
                dict(
                    name=name,
                    domain=domain,
                    light=light,
                    repeat=repeat,
                    method=method,
                    angle=angles[j],
                    side=side,
                    spp=spp,
                    key=db.key(x),
                    seed=x["seed"],
                    wave_seed=x["wavelength-seed"],
                    roulette=x["roulette"],
                    brightness=pane["brightness"],
                    hits=v["transport"]["surface_hits"],
                )
            )
    return y


def films(c, raw):
    """Integrate at finest cadence, area-average, then intersect support."""
    import numpy as np

    n = c["side"]
    out = {}
    for method in c["methods"]:
        y = expose(raw[method], c["steps"][0], c["speed"] * c["exposure_s"])
        if method == "binned":
            y = y.reshape(len(y), n, 2, n, 2).mean(axis=(2, 4))
        out[method] = y
    visible = np.logical_and.reduce([np.isfinite(y) for y in out.values()])
    check(visible.any(axis=(1, 2)).all(), "Empty movie support")
    for y in out.values():
        y[~visible] = np.nan
    return out


def _metrics(c, y, angles, threshold, calibration):
    from ..scintillation.flashes import analyze

    stats, _ = analyze(y, angles, threshold, c["speed"], calibration=calibration)
    seconds = (angles[-1] - angles[0]) / c["speed"]
    duration = stats["duration_s"]
    return dict(
        load=stats["complete"] * (duration or 0.0) / seconds,
        duration_ms=1000 * duration if duration is not None else None,
        brightness=stats["mean_luminance"],
        **{
            k: stats[k]
            for k in (
                "rate_hz",
                "onsets",
                "complete",
                "events",
                "isolated",
                "left_censored",
                "right_censored",
                "area",
                "intensity",
                "contrast",
            )
        },
    )


def measure(c, y, domain):
    """Decimate a shared movie. Report recalibration separately at 2×."""
    import numpy as np
    from ..scintillation.flashes import calibrate

    angles = c["angles"][domain]
    fixed = calibrate(y, angles)
    for step in c["steps"]:
        stride = round(step / c["steps"][0])
        frames, centres = y[::stride], angles[::stride]
        support = float(np.isfinite(frames).mean())
        for threshold in c["thresholds"]:
            stats = _metrics(c, frames, centres, threshold, fixed)
            adaptive = {}
            if threshold == PRIMARY:
                a = (
                    stats
                    if stride == 1
                    else _metrics(c, frames, centres, threshold, None)
                )
                adaptive = {k: a[k] for k in METRICS}
            yield dict(
                step=step,
                threshold=threshold,
                baseline=fixed[0],
                support=support,
                **stats,
                **{"adaptive_" + k: adaptive.get(k) for k in METRICS},
            )


def _stats(values):
    valid = [v for v in values if v is not None]
    n = len(valid)
    return (
        mean(valid) if n else None,
        stdev(valid) / math.sqrt(n) if n > 1 else None,
        n,
    )


def _diff(a, b):
    return [
        x - y if x is not None and y is not None else None
        for x, y in zip(a, b, strict=True)
    ]


def _contrast(blocks, ref):
    fields = {}
    for k in METRICS:
        delta, se, n = _stats(_diff([r[k] for r in blocks], [r[k] for r in ref]))
        fields.update({k + "_delta": delta, k + "_se": se, k + "_n": n})
    return fields


def reduce_cell(c, domain, light, records):
    """Pair all differences on movie blocks, including successive resolutions."""
    index = {
        (r["name"], r["method"], r["step"], r["threshold"], r["repeat"]): r
        for r in records
    }
    expected = (
        len(c["methods"])
        * len(c["steps"])
        * len(c["thresholds"])
        * len(c["names"])
        * c["repeats"]
    )
    check(len(index) == expected == len(records), "Missing or duplicate movie samples")
    summary, pairs, controls = [], [], []
    for method, step, threshold in product(c["methods"], c["steps"], c["thresholds"]):
        tags = dict(
            domain=domain,
            light=light,
            method=method,
            step=step,
            threshold=threshold,
            repeats=c["repeats"],
        )

        def block(name, arm=method, h=step):
            return [index[name, arm, h, threshold, i] for i in range(c["repeats"])]

        for name in c["names"]:
            sample = block(name)
            fields = {}
            for k in METRICS:
                values = [r[k] for r in sample]
                centre, se, n = _stats(values)
                diffs = (
                    _diff(values, [r[k] for r in block(name, h=step * 2)])
                    if step * 2 in c["steps"]
                    else []
                )
                delta, dse, dn = _stats(diffs)
                fields.update(
                    {
                        k: centre,
                        k + "_se": se,
                        k + "_n": n,
                        k + "_refine": delta,
                        k + "_refine_se": dse,
                        k + "_refine_n": dn,
                    }
                )
            summary.append(dict(**tags, name=name, **fields))
            if method != "standard":
                ref = "standard" if method == "keep-tir" else "keep-tir"
                controls.append(
                    dict(
                        **tags,
                        name=name,
                        reference=ref,
                        **_contrast(sample, block(name, ref)),
                    )
                )
            if threshold == PRIMARY:
                adaptive = [{k: r["adaptive_" + k] for k in METRICS} for r in sample]
                controls.append(
                    dict(
                        **tags,
                        name=name,
                        reference="adaptive",
                        **_contrast(sample, adaptive),
                    )
                )
        steep, n2 = c["names"]
        pairs.append(dict(**tags, **_contrast(block(steep), block(n2))))
    return summary, pairs, controls


def run(db, t, publish):
    c = db.manifest["movie"]
    for domain, light in product(c["domains"], c["lights"]):
        records = []
        for repeat, name in product(range(c["repeats"]), c["names"]):
            raw = {
                k: _capture(db, t, name, domain, light, repeat, k) for k in c["methods"]
            }
            movies = films(c, raw)
            del raw
            for method, y in movies.items():
                for row in measure(c, y, domain):
                    records.append(
                        dict(
                            domain=domain,
                            light=light,
                            repeat=repeat,
                            name=name,
                            method=method,
                            **row,
                        )
                    )
            del y, movies
        t["movie_samples"].extend(records)
        for key, rows in zip(
            ("movie", "movie_pairs", "movie_controls"),
            reduce_cell(c, domain, light, records),
            strict=True,
        ):
            t[key].extend(rows)
        publish()


def validate(m, t):
    c = m["movie"]
    frames = iter(t["movie_frames"])
    used = set()
    seeds = {}
    expected = {k: [] for k in ("movie", "movie_pairs", "movie_controls")}
    count = 0
    for domain, light in product(c["domains"], c["lights"]):
        angles = c["angles"][domain]
        seconds = (angles[-1] - angles[0]) / c["speed"]
        for repeat, name, method in product(
            range(c["repeats"]), c["names"], c["methods"]
        ):
            for angle in angles:
                row = next(frames, None)
                check(
                    row is not None and row["key"] not in used,
                    "Missing or duplicate movie frame",
                )
                used.add(row["key"])
                x = request(m, name, domain, light, repeat, method, angle)
                check(
                    (
                        row["domain"],
                        row["light"],
                        row["repeat"],
                        row["name"],
                        row["method"],
                        row["angle"],
                    )
                    == (domain, light, repeat, name, method, angle)
                    and (
                        row["seed"],
                        row["wave_seed"],
                        row["side"],
                        row["spp"],
                        row["roulette"],
                    )
                    == (
                        x["seed"],
                        x["wavelength-seed"],
                        x["width"],
                        x["spp"],
                        x["roulette"],
                    )
                    and row["hits"] >= 0
                    and math.isfinite(row["brightness"]),
                    "Movie capture differs from plan",
                )
                stream = (domain, light, repeat, method == "binned")
                key = (row["seed"], row["wave_seed"])
                check(seeds.setdefault(stream, key) == key, "Movie stream changed")
        records = [
            r
            for r in t["movie_samples"]
            if (r["domain"], r["light"]) == (domain, light)
        ]
        count += len(records)
        masks, baseline = {}, {}
        for r in records:
            mask_id = (r["name"], r["step"])
            base_id = (r["name"], r["method"], r["repeat"])
            check(
                0 < r["support"] <= 1
                and masks.setdefault(mask_id, r["support"]) == r["support"]
                and baseline.setdefault(base_id, r["baseline"]) == r["baseline"]
                and 0 <= r["complete"] <= r["onsets"] <= r["events"]
                and math.isclose(r["rate_hz"], r["onsets"] / seconds)
                and (r["complete"] == 0) == (r["duration_ms"] is None)
                and math.isclose(
                    r["load"],
                    r["complete"] * (r["duration_ms"] or 0.0) / 1000 / seconds,
                ),
                "Inconsistent movie support, threshold or tracks",
            )
            if r["threshold"] == PRIMARY and r["step"] == c["steps"][0]:
                check(
                    r["brightness"] == r["baseline"]
                    and all(r["adaptive_" + k] == r[k] for k in METRICS),
                    "Full-movie calibration changed",
                )
        for key, rows in zip(
            expected, reduce_cell(c, domain, light, records), strict=True
        ):
            expected[key].extend(rows)
    check(
        next(frames, None) is None
        and len(seeds) == len(set(seeds.values()))
        and count == len(t["movie_samples"]),
        "Unexpected movie samples or stream collision",
    )
    for key, rows in expected.items():
        check(t[key] == rows, "Movie summary changed: " + key)
