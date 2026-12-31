"""Crossed optical experiments. Planning and viewer imports need no NumPy."""

import math
from collections import defaultdict
from itertools import product
from statistics import mean

from ..engine import check
from ..robustness.protocol import ANCHORS, flags, pitch, target_chunks

RAW = ("forecasts", "fields")
TABLES = ("fire", "detector", *RAW)
METHODS = ("pool", "finite_half", "finite_one", "cancel_half", "finite_cancel")
METRICS = ("brightness", "fire", "motion", "extinction")
FIRE_KEYS = ("name", "light", "split", "spp", "ratio", "method", "choice")


def settings(profile):
    side, levels, trials, budgets, repeats, cell_spp = {
        "smoke": (12, 2, 2, [32, 64], 2, 32),
        "pilot": (16, 3, 2, [64, 256, 1024], 2, 128),
        "work": (24, 4, 4, [64, 128, 256, 512, 1024, 8192], 3, 1024),
    }[profile]
    n2 = list(ANCHORS["oec-n2"])
    short = n2.copy()
    short[4] = 0.5375
    cuts = {"round-n4": list(ANCHORS["round-n4"]), "oec-5375": short}
    lights = ["studio", "soft-window"]
    if profile != "smoke":
        cuts["oec-n2"] = n2
        lights.append("stripboxes")
    return {
        "cuts": cuts,
        "lights": lights,
        "holdout_cut": "oec-5375",
        "holdout_light": "soft-window",
        "side": side,
        "factors": [2**j for j in range(levels)],
        "cell_spp": cell_spp,
        "repeats": repeats,
        "fire": budgets,
        "trials": trials,
        "ratios": [2, 8],
        "methods": [*METHODS, "locked"],
    }


def cells(s):
    # Explicit order also survives sorted JSON round trips.
    for name, light in product(sorted(s["cuts"]), s["lights"]):
        held = name == s["holdout_cut"] or light == s["holdout_light"]
        yield name, light, "holdout" if held else "calibration"


def blurs(m):
    return (0.0, m["blur"])


def plan(m):
    s = m["optics"]
    width = s["side"] * max(s["factors"])
    sigma = (
        width
        * math.tan(math.radians(max(blurs(m)) / 120))
        / (math.tan(math.radians(m["field"] / 2)) * math.sqrt(8 * math.log(2)))
    )
    check(sigma <= 64, "PSF too broad on the oversampled grid")
    count = len(s["cuts"]) * len(s["lights"])
    base = 6 * s["side"] ** 2
    captures = count * len(blurs(m)) * s["repeats"] * len(s["factors"])
    budgets = []
    for n in s["fire"]:
        budgets.extend([n // 4] * 4)
        for r in s["ratios"]:
            budgets.extend(target_chunks(n * r))
    trials = count * s["trials"]
    return [
        dict(
            stage="Oversampled detector",
            arcs=captures,
            paths=captures * base * s["cell_spp"],
        ),
        dict(
            stage="Crossed fire",
            arcs=trials * len(budgets),
            paths=trials * base * sum(budgets),
        ),
    ]


def fire_jobs(m, name, light, n, trial):
    s = m["optics"]
    # Ratio zero reserves a disjoint stream for the shared four input films.
    return {
        ratio: [
            flags(
                m,
                name,
                light,
                s["side"],
                spp,
                "certification-fire",
                name,
                n,
                trial,
                ratio,
                j,
                g=s["cuts"][name],
            )
            for j, spp in enumerate(
                [n // 4] * 4 if not ratio else target_chunks(n * ratio)
            )
        ]
        for ratio in (0, *s["ratios"])
    }


def estimates(v, ratio):
    from ..robustness.optics import multiplier

    base = v["pool"]
    gap = v["sym_1"] - base
    cancellation = v["cancel_1"] - base
    return {
        "pool": base,
        "finite_half": base + multiplier(ratio) * gap,
        "finite_one": base + multiplier(ratio, 1) * gap,
        "cancel_half": v["cancel_half"],
        "finite_cancel": base + multiplier(ratio) * cancellation,
    }


def fit(rows):
    """One choice per input budget and target horizon. Resolve ties in METHODS order."""
    losses = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["split"] == "calibration" and r["method"] in METHODS:
            losses[r["spp"], r["ratio"]][r["method"]].append(r["error"] ** 2)
    return {
        key: min(METHODS, key=lambda method: mean(group[method]))
        for key, group in losses.items()
    }


def fire(db, t, publish):
    from ..firelab.optical import combine, forecasts
    from ..robustness.optics import summarize

    m = db.manifest
    s = m["optics"]
    seen = set()
    for n in s["fire"]:
        calibration = []
        for split in ("calibration", "holdout"):
            for name, light, label in cells(s):
                if split != label:
                    continue
                db.phase = f"Fire · {name} · {light} · {n} spp · {split}"
                rows = []
                inputs = [
                    fire_jobs(m, name, light, n, trial) for trial in range(s["trials"])
                ]
                # Group similarly sized jobs across trials so a short input wave
                # does not have to wait for one high-depth target on a multicore CPU.
                todo = [x for jobs in inputs for group in jobs.values() for x in group]
                todo.sort(key=lambda x: x["spp"])
                for x in todo:
                    for k in ("seed", "wavelength-seed"):
                        check(x[k] not in seen, "Fire stream reused")
                        seen.add(x[k])
                films = {
                    x["seed"]: film
                    for x, film in zip(todo, db.batch(todo), strict=True)
                }
                for trial, jobs in enumerate(inputs):
                    data = [films[x["seed"]] for group in jobs.values() for x in group]
                    v = forecasts(data[:4])
                    pos = 4
                    for ratio in s["ratios"]:
                        # Compute every prediction without consulting its target.
                        pred = estimates(v, ratio)
                        end = pos + len(jobs[ratio])
                        target = combine(data[pos:end])
                        pos = end
                        for method, value in pred.items():
                            rows.append(
                                dict(
                                    name=name,
                                    light=light,
                                    split=split,
                                    spp=n,
                                    trial=trial,
                                    ratio=ratio,
                                    target_spp=n * ratio,
                                    method=method,
                                    choice=method,
                                    base=v["pool"],
                                    estimate=value,
                                    target=target,
                                    error=value - target,
                                    gap=v["sym_1"] - v["pool"],
                                    cancellation=v["cancel_1"] - v["pool"],
                                    input_keys=[db.key(x) for x in jobs[0]],
                                    target_keys=[db.key(x) for x in jobs[ratio]],
                                )
                            )
                if split == "calibration":
                    calibration.extend(rows)
                else:
                    append_locked(rows, locked)
                    t["forecasts"].extend(rows)
                    t["fire"].extend(summarize(rows, FIRE_KEYS))
                    publish()
            if split == "calibration":
                locked = fit(calibration)
                append_locked(calibration, locked)
                t["forecasts"].extend(calibration)
                t["fire"].extend(summarize(calibration, FIRE_KEYS))
                publish()


def append_locked(rows, locked):
    rows.extend(
        [
            dict(r, method="locked")
            for r in rows
            if r["method"] == locked[r["spp"], r["ratio"]]
        ]
    )


def detector_job(m, name, light, factor, repeat, blur):
    s = m["optics"]
    # Only paired blur settings share paths. All widths have the same path count.
    return flags(
        m,
        name,
        light,
        s["side"] * factor,
        s["cell_spp"] // factor**2,
        "certification-detector",
        name,
        factor,
        repeat,
        g=s["cuts"][name],
        blur=blur,
    )


def detector_fields(db, name, light):
    from ..refine_analysis import rebin

    m = db.manifest
    s = m["optics"]
    side = s["side"]
    fixed = None
    for factor in s["factors"]:
        width = side * factor
        jobs = [
            detector_job(m, name, light, factor, i, b)
            for i, b in product(range(s["repeats"]), blurs(m))
        ]
        db.phase = f"Detector · {name} · {light} · {factor}×"
        for j, (x, cap) in enumerate(zip(jobs, db.batch(jobs), strict=True)):
            if fixed is None:
                fixed = cap["arc"]
            # GemTrace convolves both full linear films before masking. Integrate
            # the PSF-blurred subpixels onto the same coarse mask and facet labels.
            field = rebin(cap["arc"], cap["xyz"], width, fixed, side)
            common = fixed.evaluate(field)[0]
            for metric in METRICS:
                native = cap["metrics"][metric]
                if factor == 1:
                    check(abs(native - common[metric]) < 1e-11, "Rebin identity failed")
                for kind, value in (("native", native), ("fixed", common[metric])):
                    yield dict(
                        name=name,
                        light=light,
                        factor=factor,
                        width=width,
                        side=side if kind == "fixed" else width,
                        detector=kind,
                        spp=x["spp"],
                        pitch=pitch(m["field"], width),
                        fwhm=x["detector-fwhm"],
                        metric=metric,
                        value=value,
                        repeat=j // len(blurs(m)),
                        capture=db.key(x),
                    )


def detector_stats(rows, finest):
    from ..robustness.optics import stats

    values = {
        (r["repeat"], r["metric"], r["detector"], r["factor"], r["fwhm"]): r["value"]
        for r in rows
    }
    groups = defaultdict(list)
    for r in rows:
        pair = (r["repeat"], r["metric"])
        ref = (*pair, "fixed", finest)
        point = (*pair, r["detector"], r["factor"])
        r["reference"] = values[ref + (r["fwhm"],)]
        r["error"] = r["value"] - r["reference"]
        r["blur_delta"] = r["value"] - values[point + (0,)]
        r["blur_bias"] = r["blur_delta"] - (r["reference"] - values[ref + (0,)])
        groups[point[1:] + (r["fwhm"],)].append(r)
    for group in groups.values():
        meta = {
            k: group[0][k]
            for k in (
                "name",
                "light",
                "factor",
                "width",
                "side",
                "detector",
                "spp",
                "pitch",
                "fwhm",
                "metric",
            )
        }
        value, se = stats([r["value"] for r in group])
        bias, paired_se = stats([r["error"] for r in group])
        blur_bias, blur_se = stats([r["blur_bias"] for r in group])
        yield dict(
            **meta,
            value=value,
            n=len(group),
            se=se,
            bias=bias,
            paired_se=paired_se,
            reference=mean(r["reference"] for r in group),
            rmse=math.sqrt(mean(r["error"] ** 2 for r in group)),
            blur_delta=mean(r["blur_delta"] for r in group),
            blur_bias=blur_bias,
            blur_se=blur_se,
        )


def run(db, t, publish):
    s = db.manifest["optics"]
    for name, light, _ in cells(s):
        rows = list(detector_fields(db, name, light))
        t["detector"].extend(detector_stats(rows, max(s["factors"])))
        t["fields"].extend(rows)
        publish()
    fire(db, t, publish)


def validate(m, t):
    """Check the full factorial design, trial pairing, budgets and recomputed tables."""
    from ..robustness.optics import summarize

    s = m["optics"]
    expected = {
        (*cell, n, r, i, method)
        for cell, n, r, i, method in product(
            cells(s), s["fire"], s["ratios"], range(s["trials"]), s["methods"]
        )
    }
    trials = {}
    captures = {}
    for row in t["forecasts"]:
        name, light, split, n, ratio, i, method = (
            row[k]
            for k in ("name", "light", "split", "spp", "ratio", "trial", "method")
        )
        key = name, light, split, n, ratio, i, method
        check(key in expected, "Unexpected or duplicate forecast")
        expected.remove(key)
        trials[key] = row
        check(
            row["target_spp"] == n * ratio
            and row["error"] == row["estimate"] - row["target"]
            and row["cancellation"] <= 1e-12,
            "Invalid prediction or target",
        )
        if method == "pool":
            check(row["estimate"] == row["base"], "Invalid pooling baseline")
            for role, keys, count in [
                (0, row["input_keys"], 4),
                (ratio, row["target_keys"], len(target_chunks(n * ratio))),
            ]:
                check(len(keys) == count, "Incomplete trial")
                for j, value in enumerate(keys):
                    group = name, light, n, i, role, j
                    check(
                        captures.setdefault(group, value) == value,
                        "Unpaired trial input",
                    )
    check(not expected, "Missing fire trials")
    check(len(set(captures.values())) == len(captures), "Fire capture reused")
    locked = fit(t["forecasts"])
    for key, row in trials.items():
        if row["method"] == "locked":
            chosen = locked[row["spp"], row["ratio"]]
            check(
                row == dict(trials[key[:-1] + (chosen,)], method="locked"),
                "Held-out rule differs from calibration",
            )
        else:
            pool = trials[key[:-1] + ("pool",)]
            check(
                all(
                    row[k] == pool[k]
                    for k in (
                        "target",
                        "base",
                        "input_keys",
                        "target_keys",
                        "gap",
                        "cancellation",
                    )
                ),
                "Mismatched paired forecast",
            )
    check(t["fire"] == summarize(t["forecasts"], FIRE_KEYS), "Fire summary mismatch")

    keys = {
        (name, light, factor, i, b, kind, metric)
        for (name, light, _), factor, i, b, kind, metric in product(
            cells(s),
            s["factors"],
            range(s["repeats"]),
            blurs(m),
            ("fixed", "native"),
            METRICS,
        )
    }
    groups = defaultdict(list)
    for row in t["fields"]:
        key = tuple(
            row[k]
            for k in (
                "name",
                "light",
                "factor",
                "repeat",
                "fwhm",
                "detector",
                "metric",
            )
        )
        check(key in keys, "Unexpected detector observation")
        keys.remove(key)
        name, light, factor, i, b, kind, metric = key
        width = s["side"] * factor
        check(
            row["width"] == width
            and row["spp"] * factor**2 == s["cell_spp"]
            and row["side"] == (s["side"] if kind == "fixed" else width)
            and row["pitch"] == pitch(m["field"], width),
            "Detector budget mismatch",
        )
        capture_key = name, light, factor, i, b
        check(
            captures.setdefault(capture_key, row["capture"]) == row["capture"],
            "Detector comparison uses different paths",
        )
        groups[name, light].append(row)
    check(not keys, "Missing detector observations")
    check(
        len(set(captures.values())) == sum(part["arcs"] for part in plan(m)),
        "Optical capture count mismatch",
    )
    summary = []
    for group in groups.values():
        copy = [row.copy() for row in group]
        summary.extend(detector_stats(copy, max(s["factors"])))
        check(copy == group, "Detector reference mismatch")
    check(t["detector"] == summary, "Detector summary mismatch")
