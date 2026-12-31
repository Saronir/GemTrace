"""Linear detector controls and prospective finite-target predictions."""

import math
from collections import defaultdict
from statistics import mean, stdev

from ..engine import check
from ..estimators import change, robust
from ..firelab.optical import combine, forecasts
from ..refine_analysis import rebin
from .protocol import HORIZONS, PROFILES, flags, pitch, target_chunks


def multiplier(r, p=0.5):
    check(math.isfinite(p) and p > 0 and r >= 1, "Invalid extrapolation horizon")
    return -math.expm1(-p * math.log(r)) / math.expm1(p * math.log(2))


def stats(values):
    return mean(values), stdev(values) / math.sqrt(len(values)) if len(
        values
    ) > 1 else None


def summarize(rows, keys):
    groups = defaultdict(list)
    for r in rows:
        groups[tuple(r[k] for k in keys)].append(r)
    result = []
    for k, group in groups.items():
        errors = [r["estimate"] - r["target"] for r in group]
        signed, se = stats(errors)
        loss, loss_se = stats(
            [
                e**2 - (r["base"] - r["target"]) ** 2
                for r, e in zip(group, errors, strict=True)
            ]
        )
        result.append(
            dict(
                zip(keys, k, strict=True),
                n=len(errors),
                estimate=mean(r["estimate"] for r in group),
                reference=mean(r["target"] for r in group),
                bias=signed,
                se=se,
                rmse=math.sqrt(mean(v * v for v in errors)),
                mae=mean(map(abs, errors)),
                paired_mse_delta=loss,
                paired_mse_se=loss_se,
            )
        )
    return result


def detectors(db, t, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]
    for name, (light, _) in m["cases"].items():
        db.phase = "Detector · " + name
        rows = []
        for k in range(s.levels):
            width = s.width << k
            n = s.cell_budget // 4**k
            jobs = [
                flags(m, name, light, width, n, "detector", name, k, r, blur=b)
                for b in m["psfs"]
                for r in range(s.repeats)
            ]
            captures = db.batch(jobs)
            if k == 0:
                common = captures[0]["arc"]
            for j, (request, x) in enumerate(zip(jobs, captures, strict=True)):
                field = rebin(x["arc"], x["xyz"], width, common, s.width)
                vals = common.evaluate(field)[0]
                for detector, record in (("native", x["metrics"]), ("common", vals)):
                    for metric, value in vals.items():
                        if not k:
                            check(
                                abs(value - x["metrics"][metric]) < 1e-11,
                                "Rebin identity failed",
                            )
                        rows.append(
                            {
                                "name": name,
                                "light": light,
                                "width": width,
                                "spp": n,
                                "pitch": pitch(
                                    m["field"],
                                    width if detector == "native" else s.width,
                                ),
                                "fwhm": request["detector-fwhm"],
                                "detector": detector,
                                "metric": metric,
                                "repeat": j % s.repeats,
                                "value": record[metric],
                            }
                        )
        t["fields"].extend(rows)
        for i in range(0, len(rows), s.repeats * 8):
            for pos in range(8):
                group = rows[i + pos : i + 8 * s.repeats : 8]
                key = {
                    k: v for k, v in group[0].items() if k not in ("value", "repeat")
                }
                val, se = stats([r["value"] for r in group])
                t["detector"].append(dict(**key, value=val, se=se))
        publish()


def fire_trials(db, t, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]
    for n in s.fire:
        for name, (light, _) in m["cases"].items():
            db.phase = f"Fire · {name} · {n} spp"

            def job(size, i, r, j, name=name, light=light, n=n):
                return flags(m, name, light, s.width, size, "fire", name, n, i, r, j)

            # Separate 4-field inputs and independent targets at each ratio.
            for i in range(s.trials):
                batches = {
                    r: [
                        job(size, i, r, j)
                        for j, size in enumerate(target_chunks(n * r))
                    ]
                    for r in HORIZONS
                }
                inputs = [job(n // 4, i, 0, j) for j in range(4)]
                spec = inputs + [x for jobs in batches.values() for x in jobs]
                for key in ("seed", "wavelength-seed"):
                    check(
                        len({x[key] for x in spec}) == len(spec),
                        "Forecast stream collision",
                    )
                records = db.batch(spec)
                v = forecasts(records[:4])
                base = v["pool"]
                gap = v["sym_1"] - base
                start = 4
                for r, jobs in batches.items():
                    target = combine(records[start : start + len(jobs)])
                    start += len(jobs)
                    frozen = base + multiplier(r, m["power"]) * gap
                    if r == 2:
                        check(
                            abs(frozen - v["next_double"]) < 1e-13,
                            "Doubling identity failed",
                        )
                    for method, estimate in dict(
                        v, finite_half=frozen, finite_one=base + multiplier(r, 1) * gap
                    ).items():
                        t["forecasts"].append(
                            {
                                "name": name,
                                "light": light,
                                "spp": n,
                                "trial": i,
                                "ratio": r,
                                "target_spp": n * r,
                                "method": method,
                                "base": base,
                                "gap": gap,
                                "estimate": estimate,
                                "target": target,
                                "error": estimate - target,
                            }
                        )
                t["fire"] = summarize(
                    t["forecasts"], ["name", "light", "spp", "ratio", "method"]
                )
                publish()


def movement(arc, left, right, stationary=False):
    if stationary:
        return change(arc.facets(1, left), arc.facets(1, right))
    return robust(
        [change(arc.facets(i, left), arc.facets(i + 1, right)) for i in (0, 1)]
    )


def estimate_motion(arc, fields, shared, stationary):
    a, b, c, d = fields
    if shared:
        c, d = a, b
    base = movement(arc, (a + b) / 2, (c + d) / 2, stationary)
    halves = (movement(arc, a, c, stationary) + movement(arc, b, d, stationary)) / 2
    # Heuristic for an absolute difference near the cusp. Keep signed overshoot.
    signed = base + (base - halves) * multiplier(math.inf)
    if shared and stationary:
        check(base == halves == 0, "Shared stationary control moved")
    return base, halves, signed


def motion_trials(db, t, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]
    for name, (light, _) in m["cases"].items():
        for tilt in s.arcs:
            db.phase = f"Motion · {name} · {tilt} degrees"

            def job(size, role, *key, name=name, light=light, tilt=tilt):
                return flags(
                    m, name, light, s.width, size, role, name, tilt, *key, tilt=tilt
                )

            ref = db.batch([job(s.reference, "motion-reference", i) for i in range(2)])
            arc = ref[0]["arc"]
            for n in s.motion:
                captures = db.batch(
                    [
                        job(n // 2, "motion-input", n, r, i)
                        for r in range(s.trials)
                        for i in range(4)
                    ]
                )
                for i in range(s.trials):
                    fields = [x["xyz"] for x in captures[4 * i : 4 * i + 4]]
                    for stationary in [True, False] if tilt == s.arcs[0] else [False]:
                        for shared in (True, False):
                            base, halves, signed = estimate_motion(
                                arc, fields, shared, stationary
                            )
                            target = (
                                0.0
                                if stationary
                                else movement(
                                    arc, ref[0]["xyz"], ref[int(not shared)]["xyz"]
                                )
                            )
                            # The high-depth target is shared within a case. SE here
                            # conditions on that realized target, including its noise.
                            for method, v in (
                                ("pool", base),
                                ("extrapolated", signed),
                                ("clipped", max(0.0, min(1.0, signed))),
                            ):
                                t["motion_trials"].append(
                                    {
                                        "name": name,
                                        "light": light,
                                        "spp": n,
                                        "trial": i,
                                        "tilt": 0 if stationary else tilt,
                                        "coupling": "shared"
                                        if shared
                                        else "independent",
                                        "method": method,
                                        "base": base,
                                        "halves": halves,
                                        "estimate": v,
                                        "target": target,
                                        "error": v - target,
                                    }
                                )
            t["motion"] = summarize(
                t["motion_trials"],
                ["name", "light", "spp", "tilt", "coupling", "method"],
            )
            publish()


def motion_order(rows):
    """Per-trial order recovery on the fixed scene panel, with explicit ties."""
    from itertools import combinations

    groups = defaultdict(list)
    still = {}
    for row in rows:
        setting = (row["spp"], row["coupling"], row["method"], row["trial"])
        if row["tilt"] == 0:
            still[setting, row["name"]] = row["estimate"]
        else:
            groups[setting, row["tilt"]].append(row)
    result = []
    for (setting, tilt), scenes in groups.items():
        n, coupling, method, trial = setting
        comparable = inversions = ties = 0
        for left, right in combinations(scenes, 2):
            ref = left["target"] - right["target"]
            delta = left["estimate"] - right["estimate"]
            if ref:
                comparable += 1
                inversions += int(ref * delta < 0)
                ties += int(delta == 0)
        cleared = sum(row["estimate"] > still[setting, row["name"]] for row in scenes)
        result.append(
            {
                "spp": n,
                "coupling": coupling,
                "method": method,
                "trial": trial,
                "tilt": tilt,
                "cases": len(scenes),
                "above_stationary": cleared,
                "pairs": comparable,
                "inversions": inversions,
                "ties": ties,
            }
        )
    return result
