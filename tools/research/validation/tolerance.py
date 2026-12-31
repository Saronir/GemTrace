"""Local OEC optimization under paired dimensional errors and an independent audit."""

from math import ceil, isclose, isfinite, sqrt
from random import Random
from statistics import mean, stdev

from ..design import LIGHTS, NAMES, OBJECTIVES, TOL, utility
from ..engine import check, digest
from ..firelab.protocol import LIMITS, encode, seed
from ..robustness.protocol import flags

RAW = ("tolerance_draws", "tolerance_records")
TABLES = ("tolerance", *RAW)
PARENTS = ("oec-p008", "oec-5375", "oec-n2")
STAGES = ("train", "audit")


def settings(profile):
    """Absolute half-widths in the renderer's coordinates. No shop data assumed."""
    # Width, samples per score arc and guard arc, train and audit draw counts,
    # number of neighbour axes and lights, and literature sample count.
    w, spp, scan, train, audit, axes, lights, wlr = {
        "smoke": (12, 8, 8, 2, 3, 1, 1, 256),
        "pilot": (16, 32, 16, 4, 8, 2, 2, 2048),
        "work": (24, 192, 64, 12, 32, 3, 3, 8192),
    }[profile]
    return dict(
        width=w,
        spp=spp,
        scan=scan,
        wlr=wlr,
        grid=2 if profile == "smoke" else 4,
        draws=dict(train=train, audit=audit),
        lights=list(LIGHTS[:lights]),
        moves=[["lower-half", 0.01], ["pavilion", 0.2], ["crown", 0.2]][:axes],
        guards=[[10, 2], [12.5, 0.1], [22.5, 8]][: 2 if profile == "smoke" else 3],
        half_widths=list(TOL),
        limits=list(LIMITS),
        tail_fraction=0.20,
    )


def candidates(m):
    """A deterministic local stencil. Only one nominal coordinate moves at a time."""
    for parent in PARENTS:
        center = list(m["anchors"][parent])
        yield parent, parent, center
        for axis, step in m["tolerance"]["moves"]:
            k = NAMES.index(axis)
            for sign, tag in ((-1, "minus"), (1, "plus")):
                g = center.copy()
                g[k] = round(g[k] + sign * step, 10)
                yield f"{parent}-{axis}-{tag}", parent, g


def perturb(m, stage, draw, center):
    # Independent uniform errors per dimension. All designs get the *same*
    # offsets in a given draw. Zero is the nominal control, outside the sample.
    rng = Random(seed(m["master"], "tolerance-offsets", stage, draw))
    offsets = [
        rng.uniform(-a, a) if draw else 0.0 for a in m["tolerance"]["half_widths"]
    ]
    g = [round(x + d, 10) for x, d in zip(center, offsets, strict=True)]
    return [round(d, 10) for d in offsets], g


def requests(m, stage, draw, g):
    s = m["tolerance"]
    # Common path and wavelength seeds across designs, fresh in each stage.
    return [
        flags(
            m,
            "oec",
            light,
            s["width"],
            s["scan"] if j else s["spp"],
            "validation-tolerance",
            stage,
            draw,
            yaw,
            tilt,
            g=g,
            yaw=yaw,
            tilt=tilt,
            grid=s["grid"],
            optics=None if j else (s["wlr"], 2 * s["width"]),
        )
        for j, (yaw, tilt) in enumerate([[25, 8], *s["guards"]])
        for light in s["lights"]
    ]


def plan(m):
    s = m["tolerance"]
    n = sum(1 for _ in candidates(m))
    rows = []
    for stage in STAGES:
        jobs = requests(m, stage, 0, m["anchors"][PARENTS[0]])
        count = (1 + s["draws"][stage]) * n
        rows.append(
            dict(
                stage="Tolerance · " + stage,
                arcs=count * len(jobs),
                paths=count * sum(6 * x["width"] ** 2 * x["spp"] for x in jobs),
            )
        )
    return rows


def _metadata(name, stage, draw, job, key):
    return dict(
        name=name,
        stage=stage,
        draw=draw,
        key=key,
        light=job["light"],
        yaw=job["yaw"],
        tilt=job["tilt"],
        role="score" if "optics" in job else "guard",
        density=job["width"] * job["probe-grid"],
        spp=job["spp"],
        seed=job["seed"],
        wave_seed=job["wavelength-seed"],
    )


def _observation(meta, capture):
    # Every measured pane of the scoring arc must pass. For a guard we use
    # just the positive-tilt pane, as in the 95-view angular experiment.
    score = meta["role"] == "score"
    planes = capture["panes"]
    if not score:
        planes = [planes[2]]
        check(
            planes[0]["yaw"] == meta["yaw"]
            and planes[0]["elevation"] == 90 - meta["tilt"],
            "Mismatched tolerance guard",
        )
    return dict(
        **meta,
        min_return=min(p["return"] for p in planes),
        max_extinction=max(p["extinction"] for p in planes),
        window=max(p["window"] for p in planes),
        score=capture["metrics"]["score"] if score else None,
        obj=[capture["metrics"][k] for k in OBJECTIVES] if score else None,
    )


def _draw(s, name, stage, draw, offsets, g, records):
    low, dark, high = s["limits"]
    r = min(x["min_return"] for x in records)
    e = max(x["max_extinction"] for x in records)
    w = max(x["window"] for x in records)
    return dict(
        name=name,
        stage=stage,
        draw=draw,
        offsets=offsets,
        geometry=g,
        score=mean(x["score"] for x in records if x["role"] == "score"),
        min_return=r,
        max_extinction=e,
        window=w,
        passed=r >= low and e <= dark and w <= high,
        return_fail=r < low,
        extinction_fail=e > dark,
        window_fail=w > high,
    )


def _wilson(k, n):
    """Approximate two-sided 95% interval for a single simulated pass rate."""
    z = 1.959963984540054
    p = k / n
    d = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / d
    span = z * sqrt((p * (1 - p) + z**2 / (4 * n)) / n) / d
    return (0.0 if k == 0 else center - span, 1.0 if k == n else center + span)


def summarize(s, parent, draws):
    base, *sample = draws
    n = len(sample)
    scores = sorted(x["score"] for x in sample)
    count = sum(x["passed"] for x in sample)
    lo, hi = _wilson(count, n)
    return dict(
        name=base["name"],
        stage=base["stage"],
        parent=parent,
        geometry=base["geometry"],
        nominal_score=base["score"],
        nominal_pass=base["passed"],
        score=mean(scores),
        tail=mean(scores[: ceil(s["tail_fraction"] * n)]),
        draws=n,
        passed=count,
        yield_rate=count / n,
        yield_low=lo,
        yield_high=hi,
        min_return=min(x["min_return"] for x in sample),
        max_extinction=max(x["max_extinction"] for x in sample),
        window=max(x["window"] for x in sample),
        return_fail=sum(x["return_fail"] for x in sample),
        extinction_fail=sum(x["extinction_fail"] for x in sample),
        window_fail=sum(x["window_fail"] for x in sample),
        nominal_pick=False,
        robust_pick=False,
    )


def lock(rows):
    """No qualifying pick if every exact nominal design fails the training screen."""
    check(all(r["stage"] == "train" for r in rows), "Audit data cannot select a cut")
    pool = [r for r in rows if r["nominal_pass"]]
    if not pool:
        return None, None
    nominal = min(pool, key=lambda r: (-r["nominal_score"], r["name"]))
    robust = min(
        pool,
        key=lambda r: (-r["yield_low"], -r["tail"], -r["score"], r["name"]),
    )
    return nominal["name"], robust["name"]


def _finish(rows, draws, choices):
    """Fix identities in both stages and compare each cut to the nominal choice."""
    ordinary, robust = choices
    for row in rows:
        name = row["name"]
        row.update(nominal_pick=name == ordinary, robust_pick=name == robust)
        for metric, label in (("passed", "yield"), ("score", "score")):
            diff = (
                [
                    x[metric] - ref[metric]
                    for x, ref in zip(draws[name][1:], draws[ordinary][1:], strict=True)
                ]
                if ordinary
                else []
            )
            row[label + "_delta"] = mean(diff) if diff else None
            row[label + "_delta_se"] = stdev(diff) / sqrt(len(diff)) if diff else None


def run(db, t, publish):
    m = db.manifest
    s = m["tolerance"]
    for stage in STAGES:
        rows, draws = [], {}
        for name, parent, center in candidates(m):
            sample = draws[name] = []
            for draw in range(1 + s["draws"][stage]):
                db.phase = f"Tolerance · {stage} · {name} · {draw}/{s['draws'][stage]}"
                offsets, g = perturb(m, stage, draw, center)
                jobs = requests(m, stage, draw, g)
                records = [
                    _observation(
                        _metadata(name, stage, draw, job, db.key(job)), capture
                    )
                    for job, capture in zip(jobs, db.batch(jobs), strict=True)
                ]
                t["tolerance_records"].extend(records)
                sample.append(_draw(s, name, stage, draw, offsets, g, records))
            t["tolerance_draws"].extend(sample)
            rows.append(summarize(s, parent, sample))
            t["tolerance"].append(rows[-1])
            publish()
        if stage == "train":
            choices = lock(rows)
        _finish(rows, draws, choices)
        publish()


def validate(m, t):
    """Rebuild per-capture provenance and every selection from the saved observations."""
    s = m["tolerance"]
    obs = t["tolerance_records"]
    check(
        len(obs) == len({r["key"] for r in obs}) == sum(r["arcs"] for r in plan(m)),
        "Incomplete or duplicated tolerance panel",
    )
    i, all_draws, all_rows = 0, [], []
    for stage in STAGES:
        rows, draws = [], {}
        for name, parent, center in candidates(m):
            sample = draws[name] = []
            for draw in range(1 + s["draws"][stage]):
                offsets, g = perturb(m, stage, draw, center)
                records = []
                for job in requests(m, stage, draw, g):
                    r = obs[i]
                    i += 1
                    key = digest(encode([m["binary"], job]).encode())
                    meta = _metadata(name, stage, draw, job, key)
                    check(
                        all(r[k] == v for k, v in meta.items()),
                        "Tolerance stream mismatch",
                    )
                    check(
                        all(
                            isfinite(r[k]) and 0 <= r[k] <= 1
                            for k in ("min_return", "max_extinction", "window")
                        ),
                        "Invalid tolerance constraint",
                    )
                    if meta["role"] == "score":
                        check(
                            len(r["obj"]) == len(OBJECTIVES)
                            and all(isfinite(v) and v >= 0 for v in r["obj"])
                            and isclose(r["score"], utility(r["obj"]), abs_tol=1e-12),
                            "Invalid tolerance objectives",
                        )
                    else:
                        check(
                            r["score"] is None and r["obj"] is None,
                            "Unexpected guard score",
                        )
                    records.append(r)
                sample.append(_draw(s, name, stage, draw, offsets, g, records))
            all_draws.extend(sample)
            rows.append(summarize(s, parent, sample))
        if stage == "train":
            choices = lock(rows)
        _finish(rows, draws, choices)
        all_rows.extend(rows)
    check(all_draws == t["tolerance_draws"], "Tolerance draw mismatch")
    check(all_rows == t["tolerance"], "Tolerance decision mismatch")
