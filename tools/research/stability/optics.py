"""Nonlinear scoring after spatial or spectral integration of linear XYZ."""

from math import sqrt
from statistics import mean, stdev

from ..engine import check
from ..estimators import MARGINS
from ..firelab.optical import combine, forecasts, ladder, local_order
from ..refine_analysis import rebin
from .protocol import CONTROLS_BY_ID, FIXED, LIGHTS, METRICS, PROFILES, flags, grid_arms


def se(values):
    return stdev(values) / sqrt(len(values))


def detector_series(db, out, publish):
    s = PROFILES[db.manifest["profile"]]
    arms = grid_arms(s)
    # Same acquisition can serve both comparisons. Use independent streams for
    # different resolutions. The two detector reductions always share photons.
    levels = sorted({pair for a in arms.values() for pair in a})
    for name in FIXED:
        for light in LIGHTS:
            db.phase = f"Detectors · {name} · {light}"
            scores = {}
            target = None
            for w, n in levels:
                xs = [
                    flags(db.manifest, name, light, w, n, "detector", name, w, n, i)
                    for i in range(s.repeats)
                ]
                for i, rec in enumerate(db.batch(xs)):
                    arc = rec["arc"]
                    if target is None:
                        target = arc
                    common = rebin(arc, rec["xyz"], w, target, s.sides[0])
                    fixed = target.evaluate(common)[0]
                    native = rec["metrics"]
                    if w == s.sides[0]:
                        check(
                            all(abs(fixed[k] - native[k]) < 1e-12 for k in METRICS),
                            "Detector identity failed",
                        )
                    for det, v in (("native", native), ("common", fixed)):
                        row = dict(
                            name=name,
                            light=light,
                            width=w,
                            spp=n,
                            repeat=i,
                            detector=det,
                            pixels=len(arc.labels if det == "native" else target.labels),
                            **{k: v[k] for k in METRICS},
                        )
                        scores[w, n, i, det] = row
                        out["fields"].append(row)
            for arm, series in arms.items():
                for metric in METRICS:
                    for j, (w, n) in enumerate(series):
                        for det in ("native", "common"):
                            v = [scores[w, n, i, det][metric] for i in range(s.repeats)]
                            delta = err = passed = None
                            if j:
                                prev, pn = series[j - 1]
                                d = [x - scores[prev, pn, i, det][metric] for i, x in enumerate(v)]
                                delta, err = mean(d), se(d)
                                passed = abs(delta) <= MARGINS[metric]
                            out["detector"].append(
                                dict(
                                    name=name,
                                    light=light,
                                    arm=arm,
                                    metric=metric,
                                    detector=det,
                                    width=w,
                                    spp=n,
                                    effective_spp=n * (w // s.sides[0]) ** 2,
                                    value=mean(v),
                                    se=se(v),
                                    delta=delta,
                                    delta_se=err,
                                    tolerance=MARGINS[metric],
                                    within=passed,
                                )
                            )
            publish()


def references(db, out, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]
    # Round robin across scenes. Stack ids, input blocks and held-out targets
    # are disjoint by construction, with no rotations or overlapping folds.
    cases = [(name, l) for name in CONTROLS_BY_ID for l in LIGHTS]
    levels = {}
    for block in range(m["settings"]["stacks"]):
        for name, light in cases:
            db.phase = f"Reference {block + 1} · {name} · {light}"
            captures = db.batch(
                flags(m, name, light, s.ref_side, s.chunk, "reference", name, block, j)
                for j in range(s.chunks)
            )
            series = ladder(captures, s.chunk)
            del captures
            for row in series:
                levels.setdefault((name, light, row["spp"]), []).append(row["fire"])
                out["stacks"].append(
                    dict(
                        name=name,
                        light=light,
                        stack=block,
                        spp=row["spp"],
                        groups=row["groups"],
                        fire=row["fire"],
                    )
                )
            if block:
                depth = [r for r in out["depth"] if (r["name"], r["light"]) != (name, light)]
                trend = []
                for row in series:
                    n = row["spp"]
                    v = levels[name, light, n]
                    trend.append(mean(v))
                    d = (
                        [a - b for a, b in zip(v, levels[name, light, n // 2], strict=True)]
                        if n > s.chunk
                        else []
                    )
                    depth.append(
                        dict(
                            name=name,
                            light=light,
                            spp=n,
                            stacks=len(v),
                            fire=mean(v),
                            sd=stdev(v),
                            se=se(v),
                            delta=mean(d) if d else None,
                            delta_se=se(d) if d else None,
                            order=local_order(*trend[-3:]) if len(trend) >= 3 else None,
                        )
                    )
                out["depth"] = depth
            publish()
    for name, light in cases:
        db.phase = f"Held-out predictions · {name} · {light}"
        deep = levels[name, light, s.chunks * s.chunk]
        trials = []
        for i in range(s.trials):
            records = db.batch(
                flags(m, name, light, s.ref_side, s.chunk, role, name, i, j)
                for role, count in (("input", 4), ("target", 8))
                for j in range(count)
            )
            pred = forecasts(records[:4])
            target = combine(records[4:])
            for method, estimate in pred.items():
                for kind, value in (("double", target), ("deep", mean(deep))):
                    obs = dict(
                        name=name,
                        light=light,
                        block=i,
                        method=method,
                        target=kind,
                        estimate=estimate,
                        reference=value,
                        error=estimate - value,
                    )
                    out["forecasts"].append(obs)
                    trials.append(obs)
        for kind in ("double", "deep"):
            for method in pred:
                e = [r["error"] for r in trials if r["method"] == method and r["target"] == kind]
                # The shared deep mean contributes uncertainty only once.
                ref_se = se(deep) if kind == "deep" else 0.0
                out["prediction"].append(
                    dict(
                        name=name,
                        light=light,
                        method=method,
                        target=kind,
                        input_spp=4 * s.chunk,
                        target_spp=(8 if kind == "double" else s.chunks) * s.chunk,
                        trials=len(e),
                        mean_error=mean(e),
                        error_se=sqrt(se(e) ** 2 + ref_se**2),
                        rmse=sqrt(mean(x * x for x in e)),
                    )
                )
        publish()
