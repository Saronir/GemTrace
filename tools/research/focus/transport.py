"""Paired roulette experiments. Scores are always reduced from unmodified films."""

from itertools import product
from math import isclose, isfinite, sqrt
from statistics import mean, stdev

from ..engine import check
from ..robustness.protocol import flags

RAW = ("transport_records", "path_records")
TABLES = ("transport", "reference", "calibration", *RAW)
METRICS = ("brightness", "fire", "motion", "extinction")
POLICIES = ("standard", "keep-tir")
ARMS = ("standard", "keep-tir", "matched")


def settings(profile):
    side, levels, reps, targets, reference_spp, cuts, lights, pilots = {
        "smoke": (12, [8, 16], 3, 2, 32, 1, 1, 1),
        "pilot": (16, [16, 64], 6, 2, 256, 2, 1, 2),
        "work": (24, [32, 128, 512], 32, 4, 2048, 3, 2, 4),
    }[profile]
    return dict(
        names=["oec-steep", "oec-n2", "oec-p093"][:cuts],
        lights=["stripboxes", "studio"][:lights],
        width=side,
        levels=levels,
        repeats=reps,
        reference_count=targets,
        reference_spp=reference_spp,
        calibrations=pilots,
        calibration_spp=levels[1],
        tilt=8.0,
        yaw=25.0,
        policy=list(POLICIES),
    )


def cells(c):
    return product(c["names"], c["lights"])


def plan(m):
    c = m["transport"]
    cnt = len(list(cells(c)))

    def cost(title, n, budget):
        return dict(stage=title, arcs=cnt * n, paths=cnt * 6 * c["width"] ** 2 * budget)

    a = 2 * c["calibrations"]
    b = c["reference_count"]
    return [
        cost("Surface cost calibration", a, a * c["calibration_spp"]),
        cost("Independent pooled XYZ", b, b * c["reference_spp"]),
        cost(
            "Paired continuation trials",
            3 * c["repeats"] * len(c["levels"]),
            3 * c["repeats"] * sum(c["levels"]),
        ),
    ]


def request(m, name, light, role, repeat, budget, policy, spp):
    c = m["transport"]
    # No arm identifier enters the random stream. A fresh stream is used per
    # level. Multiple cuts share that stream for potential paired contrasts.
    cfg = flags(
        m,
        name,
        light,
        c["width"],
        spp,
        "focus-28-transport",
        role,
        repeat,
        budget,
        g=m["anchors"][name],
        tilt=c["tilt"],
        yaw=c["yaw"],
    )
    return dict(cfg, roulette=policy, influence="on" if role == "trial" else "off")


def matched_spp(n, ratio):
    """Approximate the baseline hit count. Round to complete spectral packets."""
    check(ratio > 0 and isfinite(ratio), "Invalid surface cost")
    return max(8, min(n, 8 * round(n / (8 * ratio))))


def paths(x, value, key, info):
    """Influence is for removal in the current dispersive pane only."""
    for i, pane in enumerate(value["panes"]):
        # Native JSON uses the renderer field order. Cached JSON is canonical.
        # CSV headers must agree for new captures and replayed captures.
        d = dict(sorted(pane["influence"].items()))
        check(
            0 <= d["share"] <= 1 + 1e-9
            and 0 <= d["dark_flips"] <= d["interior_pixels"]
            and 0 <= d["changed_pixels"] <= d["interior_pixels"]
            and isclose(
                pane["brightness"] * (1 - d["share"]),
                d["omitted_brightness"],
                abs_tol=1e-10,
            ),
            "Invalid path share or knockout",
        )
        if pane["brightness"] > 0:
            check(
                0 < d["effective_paths"] <= x["width"] ** 2 * x["spp"] + 1e-6
                and isclose(
                    d["effective_paths"] * d["squared_share_sum"], 1.0, rel_tol=1e-8
                ),
                "Invalid effective path count",
            )
        row = dict(**info, key=key, pane=i, tilt=pane["tilt"], spp=x["spp"], **d)
        for k in METRICS:
            row[k] = pane.get(k) if i or k != "motion" else None
            row["delta_" + k] = (
                row[k] - d["omitted_" + k] if row[k] is not None else None
            )
        yield row


def record(db, t, x, value, name, light, role, repeat, budget, arm):
    stats = value["transport"]
    check(
        0 <= stats["tir_events"] <= stats["surface_hits"]
        and stats["surface_hits"] > 0
        and stats["render_seconds"] >= 0,
        "Invalid transport costs",
    )
    key = db.key(x)
    info = dict(
        name=name, light=light, role=role, repeat=repeat, budget=budget, arm=arm
    )
    row = dict(
        **info,
        key=key,
        spp=x["spp"],
        paths=value["paths"],
        **stats,
        **{k: value["metrics"][k] for k in METRICS},
    )
    t["transport_records"].append(row)
    if x["influence"] == "on":
        t["path_records"].extend(paths(x, value, key, info))
    return row


def acquire(db, t, name, light, role, specs):
    # One record per unique native job, including independent reference films.
    xs = [
        request(
            db.manifest,
            name,
            light,
            role,
            j,
            b,
            "standard" if arm == "standard" else "keep-tir",
            s,
        )
        for j, b, arm, s in specs
    ]
    result = db.batch(xs)
    rows = [
        record(db, t, x, v, name, light, role, j, b, arm)
        for x, v, (j, b, arm, s) in zip(xs, result, specs, strict=True)
    ]
    return rows, result


def summarize(rows, ref, budget, arm, metric):
    a = [r for r in rows if r["arm"] == "standard"]
    b = [r for r in rows if r["arm"] == arm]
    check(
        [v["repeat"] for v in a] == [v["repeat"] for v in b] and len(a) >= 2,
        "Missing paired stream",
    )

    def average(k, group=b):
        return mean(v[k] for v in group)

    x, y = ([v[metric] for v in group] for group in (a, b))
    d = [v - u for u, v in zip(x, y, strict=True)]

    def ratio(u, v):
        return u / v if v > 0 else None

    def rmse(vs):
        return sqrt(mean((v - ref[metric]) ** 2 for v in vs))

    ratios = [
        ratio(stdev(y[:i] + y[i + 1 :]), stdev(x[:i] + x[i + 1 :]))
        for i in range(len(x))
    ]
    ratios = [v for v in ratios if v is not None]
    sd = stdev(y)
    hits = average("surface_hits")
    return dict(
        name=ref["name"],
        light=ref["light"],
        budget=budget,
        arm=arm,
        metric=metric,
        spp=b[0]["spp"],
        n=len(b),
        target=ref[metric],
        mean=mean(y),
        sd=sd,
        error=mean(y) - ref[metric],
        rmse=rmse(y),
        sd_ratio=ratio(sd, stdev(x)),
        rmse_ratio=ratio(rmse(y), rmse(x)),
        delta=mean(d),
        se=stdev(d) / sqrt(len(d)),
        leave_count=len(ratios),
        leave_low=min(ratios, default=None),
        leave_high=max(ratios, default=None),
        hits=hits,
        hit_ratio=hits / average("surface_hits", a),
        seconds=average("render_seconds"),
        variance_hits=sd * sd * hits,
        variance_seconds=sd * sd * average("render_seconds"),
    )


def run(db, t, publish):
    import numpy as np

    c = db.manifest["transport"]
    for name, light in cells(c):
        db.phase = f"Calibrate · {name} · {light}"
        ns = c["calibration_spp"]
        cal, _ = acquire(
            db,
            t,
            name,
            light,
            "calibration",
            [(i, ns, arm, ns) for i in range(c["calibrations"]) for arm in POLICIES],
        )
        hits = [
            mean(r["surface_hits"] for r in cal if r["arm"] == arm) for arm in POLICIES
        ]
        cost = hits[1] / hits[0]
        t["calibration"].append(
            dict(name=name, light=light, standard=hits[0], keep=hits[1], ratio=cost)
        )
        db.phase = f"Pooled reference · {name} · {light}"
        ns = c["reference_spp"]
        _, films = acquire(
            db,
            t,
            name,
            light,
            "reference",
            [(i, ns, POLICIES[i % 2], ns) for i in range(c["reference_count"])],
        )
        check(len({v["mask"] for v in films}) == 1, "Incompatible reference masks")
        # All films here have equal spp. Pool XYZ and frozen XYZ before scoring.
        target, _ = films[0]["arc"].evaluate(np.mean([v["xyz"] for v in films], axis=0))
        ref = dict(name=name, light=light, spp=ns * len(films), **target)
        t["reference"].append(ref)
        for level in c["levels"]:
            db.phase = f"Paired roulette · {name} · {light} · {level} spp"
            adjusted = matched_spp(level, cost)
            sizes = {"standard": level, "keep-tir": level}
            if adjusted != level:
                sizes["matched"] = adjusted
            rows = []
            for start in range(0, c["repeats"], db.jobs):
                ids = range(start, min(c["repeats"], start + db.jobs))
                specs = [(i, level, k, v) for i in ids for k, v in sizes.items()]
                batch, _ = acquire(db, t, name, light, "trial", specs)
                rows.extend(batch)
            for key in sizes:
                for metric in METRICS:
                    t["transport"].append(summarize(rows, ref, level, key, metric))
            publish()


def validate(m, t):
    c = m["transport"]
    check(
        len(t["reference"]) == len(t["calibration"]) == len(list(cells(c))),
        "Incomplete calibration",
    )
    records = t["transport_records"]
    check(len({r["key"] for r in records}) == len(records), "Duplicate transport key")
    expected = set()
    for cal in t["calibration"]:
        name, light = cal["name"], cal["light"]
        for n in c["levels"]:
            arms = ARMS if matched_spp(n, cal["ratio"]) != n else POLICIES
            expected.update((name, light, n, arm, k) for arm in arms for k in METRICS)
    actual = {
        (r["name"], r["light"], r["budget"], r["arm"], r["metric"])
        for r in t["transport"]
    }
    check(
        expected == actual
        and len(expected) == len(t["transport"])
        and all(r["n"] == c["repeats"] for r in t["transport"]),
        "Missing transport contrasts",
    )
