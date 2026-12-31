"""Use four disjoint films per trial to test pooling and transport at the same time."""

from itertools import combinations, product
from math import isclose, isfinite, log2, sqrt
from statistics import mean

from ..engine import check
from ..firelab.protocol import seed
from ..focus.transport import POLICIES, matched_spp
from ..robustness.protocol import flags

RAW = ("fire_captures", "fire_trials", "fire_ladder", "fire_calibration")
TABLES = ("pooling", "roulette", "fire_targets", *RAW)
PARTS = (1, 2, 4)


def settings(profile):
    side, levels, reps, refs, chunk, pilots, lights, resamples = {
        "smoke": (12, [32, 128], 3, 2, 128, 1, 1, 200),
        "pilot": (16, [32, 128, 512], 6, 4, 512, 2, 2, 1000),
        "overnight": (24, [32 << i for i in range(8)], 16, 8, 8192, 4, 2, 4000),
    }[profile]
    return dict(
        names=["oec-steep", "oec-n2"],
        lights=["stripboxes", "studio"][:lights],
        width=side,
        levels=levels,
        repeats=reps,
        reference_count=refs,
        reference_spp=chunk,
        calibrations=pilots,
        calibration_spp=min(levels[-1], 256),
        partitions=list(PARTS),
        bootstrap=resamples,
        tilt=8.0,
        yaw=25.0,
        policy=list(POLICIES),
    )


def cells(c):
    return product(c["names"], c["lights"])


def plan(m):
    c = m["fire"]
    count = len(list(cells(c)))
    n = c["repeats"] * 4
    a, b = n * len(c["levels"]), c["repeats"] * sum(c["levels"])

    def row(title, arcs, budgets):
        return dict(
            stage=title, arcs=count * arcs, paths=6 * count * c["width"] ** 2 * budgets
        )

    # Matched work cannot exceed equal rays. If rounded sizes coincide only one
    # arm is run. Both transport policies reuse these same films for pooling.
    k, r = c["calibrations"], c["reference_count"]
    return [
        row("Pooling · standard trials", a, b),
        row(
            "Transport · pilots, targets, TIR",
            2 * (a + k + r),
            2 * (b + k * c["calibration_spp"] + r * c["reference_spp"]),
        ),
    ]


def sizes(n, cost):
    """Per-film budgets. Four equally weighted films make one trial."""
    check(n > 0 and n % 32 == 0, "Expected four whole packet groups")
    v = n // 4
    adjusted = matched_spp(v, cost)
    arms = dict.fromkeys(POLICIES, v)
    if adjusted < v:
        arms["matched"] = adjusted
    return arms


def request(m, name, light, role, arm, budget, repeat, film, spp):
    c = m["fire"]
    policy = "standard" if arm == "standard" else "keep-tir"
    # No trial arm or geometry in the stream key. Each reference policy uses a
    # separate pool. Calibration and the two trial arms are paired by film.
    stream = policy if role == "reference" else "paired"
    x = flags(
        m,
        name,
        light,
        c["width"],
        spp,
        "paired-29-fire",
        role,
        stream,
        budget,
        repeat,
        film,
        g=m["anchors"][name],
        tilt=c["tilt"],
        yaw=c["yaw"],
    )
    return dict(x, roulette=policy)


def capture(db, t, name, light, role, budget, specs):
    xs = [
        request(db.manifest, name, light, role, arm, budget, j, k, s)
        for arm, j, k, s in specs
    ]
    films = db.batch(xs)
    for x, v, (arm, j, k, s) in zip(xs, films, specs, strict=True):
        z = v["transport"]
        check(
            0 <= z["tir_events"] <= z["surface_hits"]
            and z["surface_hits"] > 0
            and z["render_seconds"] >= 0,
            "Invalid transport counter",
        )
        t["fire_captures"].append(
            dict(
                name=name,
                light=light,
                role=role,
                budget=budget,
                arm=arm,
                repeat=j,
                film=k,
                key=db.key(x),
                spp=s,
                paths=v["paths"],
                **z,
                **v["metrics"],
            )
        )
    return films


def pool(films):
    import numpy as np

    check(len({v["mask"] for v in films}) == 1, "Pooling incompatible masks")
    return films[0]["arc"].evaluate(np.mean([v["xyz"] for v in films], axis=0))


def partition(films):
    """Enumerate all equally likely half splits. Their unit is still one trial."""
    check(
        len(films) == 4 and len({v["paths"] for v in films}) == 1,
        "Partition comparison requires four equal films",
    )
    out = {}
    for parts in PARTS:
        # Six unordered pairs = three equally weighted two-vs-two partitions.
        groups = [pool(v) for v in combinations(films, 4 // parts)]
        out[parts] = dict(
            fire=mean(g["fire"] for g, _ in groups),
            brightness=mean(g["brightness"] for g, _ in groups),
            pane_mean=mean(mean(p["fire"] for p in panes) for _, panes in groups),
            pane_min=mean(min(p["fire"] for p in panes) for _, panes in groups),
        )
    for r in out.values():
        r.update(
            gap=r["fire"] - out[1]["fire"],
            view_gap=0.75 * (r["pane_mean"] - out[1]["pane_mean"]),
            worst_gap=0.25 * (r["pane_min"] - out[1]["pane_min"]),
            brightness_error=abs(r["brightness"] - out[1]["brightness"]),
        )
        check(
            isclose(
                r["brightness"], out[1]["brightness"], rel_tol=1e-12, abs_tol=1e-12
            ),
            "Pooling changed brightness",
        )
        check(
            isclose(r["gap"], r["view_gap"] + r["worst_gap"], abs_tol=1e-12),
            "Incorrect fire decomposition",
        )
    return out


def calibrate(db, t, name, light, c):
    n, k = c["calibration_spp"], c["calibrations"]
    specs = [(a, j, 0, n) for a in POLICIES for j in range(k)]
    films = capture(db, t, name, light, "calibration", n, specs)
    hits = [v["transport"]["surface_hits"] for v in films]
    p, q = mean(hits[:k]), mean(hits[k:])
    t["fire_calibration"].append(
        dict(name=name, light=light, standard=p, keep=q, ratio=q / p)
    )
    return q / p


def references(db, t, name, light, c):
    n, k = c["reference_spp"], c["reference_count"]
    specs = [(a, j, 0, n) for a in POLICIES for j in range(k)]
    films = capture(db, t, name, light, "reference", n, specs)
    refs = {}
    # Even the smallest combined reference contains equal work from each
    # policy. Contiguous subgroups double from pairs to the full reference.
    combined = [v for pair in zip(films[:k], films[k:], strict=True) for v in pair]
    for a, subset in zip(
        (*POLICIES, "shared"), [films[:k], films[k:], combined], strict=True
    ):
        score, _ = pool(subset)
        refs[a] = score["fire"]
        t["fire_targets"].append(
            dict(name=name, light=light, arm=a, spp=n * len(subset), **score)
        )
        # Disjoint chunks within each level, nested across levels.
        size = 2 if a == "shared" else 1
        while size <= len(subset):
            for j in range(0, len(subset), size):
                group, _ = pool(subset[j : j + size])
                t["fire_ladder"].append(
                    dict(
                        name=name,
                        light=light,
                        arm=a,
                        spp=n * size,
                        block=j // size,
                        **group,
                    )
                )
            size *= 2
    return refs


def trials(db, t, name, light, c, budget, cost):
    arms = sizes(budget, cost)
    records = []
    # One level stays resident. The store schedules waves of up to db.jobs
    # captures, even when a paired block does not fill a whole wave.
    specs = [
        (a, j, k, s)
        for j in range(c["repeats"])
        for a, s in arms.items()
        for k in range(4)
    ]
    films = capture(db, t, name, light, "trial", budget, specs)
    for i in range(0, len(films), 4):
        a, j, _, s = specs[i]
        group = films[i : i + 4]
        hits = sum(v["transport"]["surface_hits"] for v in group)
        seconds = sum(v["transport"]["render_seconds"] for v in group)
        for parts, r in partition(group).items():
            records.append(
                dict(
                    name=name,
                    light=light,
                    budget=budget,
                    arm=a,
                    spp=4 * s,
                    repeat=j,
                    parts=parts,
                    hits=hits,
                    seconds=seconds,
                    **r,
                )
            )
    t["fire_trials"].extend(records)
    return records


def ratio(a, b):
    return float(a / b) if b else None


def local_power(previous, current, factor):
    """Apparent exponent of the order gap, where both values are positive."""
    if previous is None or previous <= 0 or current <= 0:
        return None
    return log2(previous / current) / log2(factor)


def interval(values):
    import numpy as np

    finite = values[np.isfinite(values)]
    if finite.size != values.size:
        return None, None
    return tuple(map(float, np.quantile(finite, [0.025, 0.975])))


def summarize(t, records, refs, master, c, last):
    import numpy as np

    first = records[0]
    name, light, n = (first[k] for k in ("name", "light", "budget"))
    # The same bootstrap row indices apply to every arm, partition and cut
    # sharing this light and budget. A trial block is the unit of replication.
    reps = c["repeats"]
    rng = np.random.default_rng(seed("paired-29-bootstrap", master, light, n))
    ids = rng.integers(reps, size=(c["bootstrap"], reps))

    def select(a, p):
        rows = [r for r in records if r["arm"] == a and r["parts"] == p]
        check([r["repeat"] for r in rows] == list(range(reps)), "Missing paired trial")
        return rows

    def values(rows, k):
        return np.array([r[k] for r in rows], dtype=float)

    def rmse(v, target=refs["shared"]):
        return float(np.sqrt(np.mean((v - target) ** 2)))

    baseline = select("standard", 1)
    x = values(baseline, "fire")
    bx = np.mean((x[ids] - refs["shared"]) ** 2, axis=1)
    for arm in dict.fromkeys(r["arm"] for r in records):
        pooled = select(arm, 1)
        y = values(pooled, "fire")
        head = dict(
            name=name, light=light, budget=n, arm=arm, spp=pooled[0]["spp"], n=reps
        )
        for p in PARTS:
            samples = select(arm, p)
            v = values(samples, "fire")
            g = values(samples, "gap")
            lo, hi = interval(g[ids].mean(axis=1))
            previous = last.get((arm, p))
            power = None
            if previous is not None:
                old_spp, old_gap = previous
                if head["spp"] > old_spp:
                    power = local_power(old_gap, float(g.mean()), head["spp"] / old_spp)
            last[(arm, p)] = (head["spp"], float(g.mean()))
            t["pooling"].append(
                dict(
                    **head,
                    parts=p,
                    fire=float(v.mean()),
                    pooled=float(y.mean()),
                    gap=float(g.mean()),
                    relative=ratio(g.mean(), y.mean()),
                    se=float(g.std(ddof=1) / sqrt(reps)),
                    lo=lo,
                    hi=hi,
                    power=power,
                    sd=float(v.std(ddof=1)),
                    error=float(v.mean() - refs["shared"]),
                    rmse=rmse(v),
                    view_gap=float(values(samples, "view_gap").mean()),
                    worst_gap=float(values(samples, "worst_gap").mean()),
                    brightness_error=float(values(samples, "brightness_error").max()),
                )
            )
        by = np.mean((y[ids] - refs["shared"]) ** 2, axis=1)
        lo, hi = interval(
            np.sqrt(np.divide(by, bx, out=np.full_like(bx, np.nan), where=bx > 0))
        )
        hits, seconds = (float(values(pooled, k).mean()) for k in ("hits", "seconds"))
        t["roulette"].append(
            dict(
                **head,
                target=refs["shared"],
                mean=float(y.mean()),
                sd=float(y.std(ddof=1)),
                error=float(y.mean() - refs["shared"]),
                rmse=rmse(y),
                sd_ratio=ratio(y.std(ddof=1), x.std(ddof=1)),
                rmse_ratio=ratio(rmse(y), rmse(x)),
                lo=lo,
                hi=hi,
                ratio_standard_ref=ratio(
                    rmse(y, refs["standard"]), rmse(x, refs["standard"])
                ),
                ratio_keep_ref=ratio(
                    rmse(y, refs["keep-tir"]), rmse(x, refs["keep-tir"])
                ),
                hits=hits,
                seconds=seconds,
                hit_ratio=ratio(hits, values(baseline, "hits").mean()),
                seconds_ratio=ratio(seconds, values(baseline, "seconds").mean()),
                improved=int(
                    np.sum(np.abs(y - refs["shared"]) < np.abs(x - refs["shared"]))
                ),
            )
        )


def run(db, t, publish):
    c = db.manifest["fire"]
    for name, light in cells(c):
        db.phase = f"Surface cost · {name} · {light}"
        cost = calibrate(db, t, name, light, c)
        db.phase = f"Independent targets · {name} · {light}"
        refs = references(db, t, name, light, c)
        last = {}
        for n in c["levels"]:
            db.phase = f"Pooling and roulette · {name} · {light} · {n} spp"
            records = trials(db, t, name, light, c, n, cost)
            summarize(t, records, refs, db.manifest["master"], c, last)
            publish()


def validate(m, t):
    c = m["fire"]
    records = t["fire_captures"]
    check(len({r["key"] for r in records}) == len(records), "Duplicate fire film")
    costs = {(r["name"], r["light"]): r["ratio"] for r in t["fire_calibration"]}
    check(
        set(costs) == set(cells(c)) and len(costs) == len(t["fire_calibration"]),
        "Missing cost pilot",
    )
    targets = {
        (n, l, a): c["reference_spp"]
        * c["reference_count"]
        * (2 if a == "shared" else 1)
        for n, l in cells(c)
        for a in (*POLICIES, "shared")
    }
    check(
        len(t["fire_targets"]) == len(targets)
        and {(r["name"], r["light"], r["arm"]): r["spp"] for r in t["fire_targets"]}
        == targets,
        "Incomplete finite targets",
    )
    ladder = {}
    for r in t["fire_ladder"]:
        key = (r["name"], r["light"], r["arm"])
        ladder.setdefault(key, []).append((r["spp"], r["block"]))
    for key, total in targets.items():
        chunk = c["reference_spp"] * (2 if key[2] == "shared" else 1)
        steps = [chunk << j for j in range(c["reference_count"].bit_length())]
        check(
            ladder.get(key) == [(s, j) for s in steps for j in range(total // s)],
            "Missing reference ladder block",
        )
    check(ladder.keys() == targets.keys(), "Unknown reference cell")
    expected = {
        (n, l, b, a, s * 4)
        for (n, l), cost in costs.items()
        for b in c["levels"]
        for a, s in sizes(b, cost).items()
    }

    def rows(key, add=()):
        return [
            tuple(r[k] for k in ("name", "light", "budget", "arm", "spp", *add))
            for r in t[key]
        ]

    parts = {(*job, p) for job in expected for p in PARTS}
    check(
        len(t["roulette"]) == len(expected)
        and set(rows("roulette")) == expected
        and len(t["pooling"]) == len(parts)
        and set(rows("pooling", ("parts",))) == parts,
        "Incomplete pooling or transport summary",
    )
    samples = rows("fire_trials", ("parts", "repeat"))
    check(
        len(samples) == len(parts) * c["repeats"]
        and set(samples) == {(*job, j) for job in parts for j in range(c["repeats"])},
        "Missing fire block",
    )
    count = (
        2 * len(costs) * (c["reference_count"] + c["calibrations"])
        + len(expected) * c["repeats"] * 4
    )
    check(
        len(records) == count
        and all(r["paths"] == 6 * c["width"] ** 2 * r["spp"] for r in records),
        "Incomplete fire captures",
    )
    for r in t["pooling"]:
        check(
            isfinite(r["fire"])
            and isclose(r["fire"] - r["pooled"], r["gap"], abs_tol=1e-12)
            and isclose(r["view_gap"] + r["worst_gap"], r["gap"], abs_tol=1e-12)
            and (r["parts"] != 1 or r["gap"] == 0),
            "Invalid partition comparison",
        )
