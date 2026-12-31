"""Block estimates on identical detector support. Only XYZ can be pooled."""

import itertools
import math
from statistics import mean, stdev

import numpy as np

from ..engine import check
from ..estimators import fire, robust
from .protocol import LIGHTS, PROFILES, methods, scene_flags, variants


def score(arc, field):
    return robust([fire(field[ix, :3], field[ix, 3:]) for ix, _, _ in arc.panes])


def combine(records):
    check(len({r["mask"] for r in records}) == 1, "Mismatched pooled detector")
    return score(records[0]["arc"], np.mean([r["xyz"] for r in records], axis=0))


def sd(x):
    return stdev(x) if len(x) > 1 else None


def local_order(a, b, c):
    return math.log2((a - b) / (b - c)) if a > b > c else None


def spread(records, baseline, target, ref_spp):
    f = [r["metrics"]["fire"] for r in records]
    b = [r["metrics"]["fire"] for r in baseline]
    paired = [x - y for x, y in zip(f, b, strict=True)]
    s = stdev(f)
    t = mean(r["seconds"] for r in records)
    err = [x - target for x in f]
    return {
        "fire": mean(f),
        "sd": s,
        "se": s / math.sqrt(len(f)),
        "reps": len(f),
        "seconds": t,
        "mean_error": mean(err),
        "rmse": math.sqrt(mean(x * x for x in err)),
        "mae": mean(map(abs, err)),
        "reference": target,
        "ref_spp": ref_spp,
        "paired_delta": mean(paired),
        "paired_se": stdev(paired) / math.sqrt(len(f)),
        "variance_ratio": (stdev(b) / s) ** 2 if s else None,
        "efficiency": (stdev(b) / s) ** 2 * mean(r["seconds"] for r in baseline) / t
        if s
        else None,
    }


def ladder(records, chunk):
    """Independent disjoint pools within a level, nested across levels."""
    result = []
    k = 1
    while k <= len(records):
        vals = [combine(records[i : i + k]) for i in range(0, len(records) - k + 1, k)]
        result.append(
            {
                "spp": k * chunk,
                "groups": len(vals),
                "fire": mean(vals),
                "sd": sd(vals),
                "se": stdev(vals) / math.sqrt(len(vals)) if len(vals) > 1 else None,
                "order": None,
                "predicted": None,
                "prediction_error": None,
            }
        )
        if len(result) >= 3:
            a, b, c = [r["fire"] for r in result[-3:]]
            forecast = b + (b - a) / math.sqrt(2)
            result[-1].update(
                order=local_order(a, b, c),
                predicted=forecast,
                prediction_error=forecast - c,
            )
        k *= 2
    return result


def case_order(records):
    # Use the same number of blocks at every level, averaging overlapping subsets.
    n = len(records)
    sizes = [1, 2, 4, 8] if n >= 8 else [1, 2, 4]
    vals = [
        mean(combine(group) for group in itertools.combinations(records, size))
        for size in sizes
    ]
    return {
        "order": local_order(*vals[-3:]),
        "early_order": local_order(*vals[:3]) if n >= 8 else None,
        "order_factor": sizes[-1],
    }


def cancellation(arc, x, y):
    """Contribution of norm contraction to the pooled minus half score."""

    def color(m):
        d = m[:, 0] + 15 * m[:, 1] + 3 * m[:, 2]
        return np.divide(
            m[:, :2] * [4.0, 9.0],
            d[:, None],
            out=np.zeros_like(m[:, :2]),
            where=d[:, None] > 1e-12,
        )

    def weight(m):
        return np.maximum(0, np.minimum(m[:, 1], m[:, 4]))

    def h(m):
        return weight(m)[:, None] * (color(m[:, :3]) - color(m[:, 3:]))

    def mass(z):
        return np.linalg.norm(z, axis=1).sum()

    terms, values = [], []
    for ids, _, _ in arc.panes:
        a, b = x[ids], y[ids]
        w = weight((a + b) * 0.5).sum()
        u, v = h(a), h(b)
        terms.append((mass((u + v) / 2) - (mass(u) + mass(v)) / 2) / w if w else 0.0)
        values.append(mass(h((a + b) / 2)) / w if w else 0.0)
    return float(0.75 * np.mean(terms) + 0.25 * terms[int(np.argmin(values))])


def forecasts(records):
    """Three balanced splits of four fields. Never use the target to fit a multiplier."""
    check(len(records) == 4, "Four independent captures required")
    p = combine(records)
    h = mean(combine(list(pair)) for pair in itertools.combinations(records, 2))
    a = [r["xyz"] for r in records]
    c = mean(
        cancellation(
            records[0]["arc"],
            (a[0] + a[i]) / 2,
            np.mean([a[j] for j in range(1, 4) if j != i], axis=0),
        )
        for i in range(1, 4)
    )
    check(c <= 1e-12, "Invalid norm contraction")
    return {
        "pool": p,
        "mean_score": mean(r["metrics"]["fire"] for r in records),
        "sym_1": 2 * p - h,
        "sym_half": p + (p - h) / (math.sqrt(2) - 1),
        "cancel_1": p + c,
        "cancel_half": p + c / (math.sqrt(2) - 1),
        "next_double": p + (p - h) / math.sqrt(2),
    }


def run_optical(db, results, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]
    for kind, anchors in m["specimens"].items():
        for family, geometry in anchors.items():
            for light in LIGHTS:
                meta = {"specimen": kind, "family": family, "light": light}
                db.phase = f"{kind} {family} {light}"

                def job(
                    n,
                    source,
                    i,
                    *,
                    family=family,
                    geometry=geometry,
                    light=light,
                    **kwargs,
                ):
                    # Fixed streams pair all variants of a scene and both cuts.
                    return scene_flags(
                        family,
                        geometry,
                        light,
                        s.side,
                        n,
                        (m["master"], light, source, i),
                        **kwargs,
                    )

                db.progress(True)
                depth = db.batch(
                    job(s.chunk, "depth", i) for i in range(s.chunks * m["stacks"])
                )
                target = combine(depth)
                ref_spp = s.chunk * len(depth)
                for a in ladder(depth, s.chunk):
                    results["depth"].append(dict(**meta, **a))
                # Three rotations of disjoint four-field tests and eight-field
                # targets per set of twelve. Folds overlap, so keep block ids.
                for i in range(0, len(depth) - 11, 12):
                    group = depth[i : i + 12]
                    for first in (0, 4, 8):
                        whole = combine(group[:first] + group[first + 4 :])
                        for name, v in forecasts(group[first : first + 4]).items():
                            results["forecast"].append(
                                dict(
                                    **meta,
                                    block=i // 12,
                                    part=first // 4,
                                    method=name,
                                    spp=s.chunk * 4,
                                    target=whole,
                                    estimate=v,
                                    error=v - whole,
                                )
                            )
                base = {}
                for label, params in variants(m["profile"]):
                    db.phase = f"{kind} {family} {light} · {label}"
                    control = label == "base"
                    ref = (
                        depth[:4]
                        if control
                        else db.batch(
                            job(s.chunk, "depth", i, panel=params) for i in range(4)
                        )
                    )
                    panel_target = combine(ref)
                    rv = []
                    for n in s.levels:
                        rec = db.batch(
                            job(n, "test", i, panel=params) for i in range(s.repeats)
                        )
                        if control:
                            base[n] = rec
                        stat = spread(rec, base[n], panel_target, 4 * s.chunk)
                        box = rec[0]["panels"][0]
                        rv.append(
                            dict(
                                **meta,
                                variant=label,
                                spp=n,
                                **stat,
                                power=rec[0]["power"],
                                width_deg=math.degrees(box["width_rad"]),
                                height_deg=math.degrees(box["height_rad"]),
                                radiance=box["radiance"],
                            )
                        )
                    order = case_order(rec)
                    for row in rv:
                        results["illumination"].append(
                            dict(
                                **row,
                                **order,
                                order_end=s.chunk * order["order_factor"],
                            )
                        )
                    if control:
                        publish()
                for stage, label, k, p, w in methods():
                    db.phase = f"{kind} {family} {light} · {stage} {label}"
                    for n in s.levels:
                        if n < 32:
                            continue
                        rec = (
                            base[n]
                            if (k, p, w) == (8, "iid", "packet")
                            else db.batch(
                                job(n, "test", i, packet=k, pixel=p, wave=w)
                                for i in range(s.repeats)
                            )
                        )
                        stat = spread(rec, base[n], target, ref_spp)
                        results[stage].append(
                            dict(
                                **meta,
                                method=label,
                                spp=n,
                                packet=k,
                                camera=n // k,
                                pixel=p,
                                wave=w,
                                **stat,
                            )
                        )
                publish()
    # Group expensive native jobs to avoid using one worker for each long run.
    dedicated = []
    for kind, anchors in m["specimens"].items():
        for f, l in [("oec", "studio"), ("round", "stripboxes")]:
            for n in s.native:
                x = scene_flags(
                    f, anchors[f], l, s.side, n, (m["master"], l, "native", n)
                )
                dedicated.append((kind, f, l, n, x))
    db.phase = "Single high-budget renders"
    db.progress(True)
    for (kind, f, l, n, x), r in zip(
        dedicated, db.batch(x[-1] for x in dedicated), strict=True
    ):
        paired = next(
            y
            for y in results["depth"]
            if (y["specimen"], y["family"], y["light"], y["spp"]) == (kind, f, l, n)
        )
        a = r["metrics"]["fire"]
        results["native"].append(
            {
                "specimen": kind,
                "family": f,
                "light": l,
                "spp": n,
                "fire": a,
                "pooled": paired["fire"],
                "difference": a - paired["fire"],
                "seconds": r["seconds"],
            }
        )
    publish()
