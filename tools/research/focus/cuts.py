"""Paired two-coordinate N2 search with independent cutting errors and grid checks."""

from itertools import product
from math import isclose, isfinite
from random import Random
from statistics import mean

from ..certification import directions
from ..design import LIGHTS, OBJECTIVES, TOL, utility
from ..engine import check, digest
from ..firelab.protocol import LIMITS, encode, seed
from ..robustness.protocol import flags
from ..validation import tolerance

RAW = ("cut_draws", "cut_records", "probes")
TABLES = ("cuts", *RAW)
STAGES = ("train", "audit")


def settings(profile):
    """Keep original N2, shortened N2 and the steeper challenger in every profile."""
    side, spp, scan, wlr, lamps, n, a, lengths, angles = {
        "smoke": (12, 32, 16, 256, 1, 2, 3, [], []),
        "pilot": (16, 32, 16, 2048, 2, 4, 8, [0.55], [0.1]),
        "work": (24, 192, 64, 8192, 3, 12, 32, [0.525, 0.55], [0.1, 0.3]),
    }[profile]
    return dict(
        width=side,
        spp=spp,
        scan=scan,
        wlr=wlr,
        grid=2 if profile == "smoke" else 4,
        lower=sorted([0.5375, 0.5694522299, *lengths]),
        pavilion_offsets=sorted([0.0, 0.2, *angles]),
        half_widths=list(TOL),
        draws=dict(train=n, audit=a),
        lights=list(LIGHTS[:lamps]),
        guards=[[10, 2], [12.5, 0.1], [22.5, 8]][: 1 if profile == "smoke" else 3],
        limits=list(LIMITS),
        tail_fraction=0.20,
        return_trigger=0.0075,
        window_trigger=0.0025,
        refinement=[2, 4],
    )


def candidates(m):
    s = m["cuts"]
    base = m["anchors"]["oec-n2"]
    aliases = {
        tuple(m["anchors"][name]): name for name in ("oec-n2", "oec-5375", "oec-steep")
    }
    for lower, offset in product(s["lower"], s["pavilion_offsets"]):
        g = list(base)
        g[2], g[4] = round(base[2] + offset, 10), lower
        # The short identifier encodes the nominal lower halves and pavilion increment.
        tag = f"oec-l{round(lower * 10000)}-p{round(offset * 100):02d}"
        yield aliases.get(tuple(g), tag), g


def perturb(m, stage, draw, center):
    rng = Random(seed(m["master"], "focus-28-offsets", stage, draw))
    errors = [
        round(rng.uniform(-a, a), 10) if draw else 0.0 for a in m["cuts"]["half_widths"]
    ]
    return errors, [round(x + d, 10) for x, d in zip(center, errors, strict=True)]


def requests(m, stage, draw, geometry):
    s = m["cuts"]
    return [
        flags(
            m,
            "oec",
            light,
            s["width"],
            s["scan"] if guard else s["spp"],
            "focus-28-cuts",
            stage,
            draw,
            yaw,
            tilt,
            g=geometry,
            yaw=yaw,
            tilt=tilt,
            grid=s["grid"],
            optics=None if guard else (s["wlr"], 2 * s["width"]),
        )
        for guard, (yaw, tilt) in enumerate([[25, 8], *s["guards"]])
        for light in s["lights"]
    ]


def plan(m):
    s = m["cuts"]
    jobs = requests(m, "train", 0, m["anchors"]["oec-n2"])
    rows = []
    for stage in STAGES:
        n = len(list(candidates(m))) * (1 + s["draws"][stage])
        poses = (3 + len(s["guards"])) * n
        rows.append(
            dict(
                stage="Cut grid · " + stage,
                arcs=len(jobs) * n,
                paths=sum(6 * x["width"] ** 2 * x["spp"] for x in jobs) * n,
                grids=poses * len(s["refinement"]),
                probes=poses
                * sum((s["width"] * s["grid"] * k) ** 2 for k in s["refinement"]),
            )
        )
    return rows


def _poses(job):
    y, a = job["yaw"], job["tilt"]
    # Rocking represents a negative tilt via the opposite viewing azimuth.
    return [(y - 180, a), (y, 0.1), (y, a)] if "optics" in job else [(y, a)]


def _observe(meta, job, capture):
    panes = capture["panes"] if "optics" in job else [capture["panes"][2]]
    samples = []
    for (yaw, tilt), p in zip(_poses(job), panes, strict=True):
        check(
            p["yaw"] == yaw
            and p["elevation"] == 90 - tilt
            and p["light"] == job["light"],
            "Unexpected cut study pane",
        )
        samples.append([p["return"], p["window"], p["extinction"]])
    return dict(
        **meta,
        samples=samples,
        score=capture["metrics"]["score"] if "optics" in job else None,
        obj=[capture["metrics"][k] for k in OBJECTIVES] if "optics" in job else None,
    )


def _views(jobs, records):
    """Combine only repeated lighting of the same view, keeping worst extinction."""
    views = {}
    for job, r in zip(jobs, records, strict=True):
        if "optics" in job:
            check(
                len(r["obj"]) == len(OBJECTIVES)
                and all(isfinite(v) and v >= 0 for v in r["obj"])
                and isclose(utility(r["obj"]), r["score"], abs_tol=1e-12),
                "Incorrect cut utility",
            )
        else:
            check(r["obj"] is None and r["score"] is None, "Unexpected guard score")
        for pose, (ret, win, dark) in zip(_poses(job), r["samples"], strict=True):
            check(all(0 <= v <= 1 for v in (ret, win, dark)), "Invalid screen value")
            view = views.setdefault(pose, dict(ret=[ret], win=[win], dark=dark))
            check(
                ret == view["ret"][0] and win == view["win"][0],
                "Cut geometry changed with lighting",
            )
            view["dark"] = max(view["dark"], dark)
    return views


def _trigger(s, v):
    ret, _, win = s["limits"]
    r, w = v["ret"], v["win"]
    if len(r) == 1:
        return (
            abs(r[0] - ret) <= s["return_trigger"]
            or abs(w[0] - win) <= s["window_trigger"]
        )
    return directions.ambiguous(*r[-2:], ret, 0.0005) or directions.ambiguous(
        *w[-2:], win, 0.0001
    )


def _key(m, job):
    return digest(encode([m["binary"], job]).encode())


def _refine(m, name, stage, batch, cache, take):
    """Batch by density for parallel dispatch. Nominal grids are stage independent."""
    s = m["cuts"]
    for factor in s["refinement"]:
        pending = []
        for draw, (g, _, _, views) in enumerate(batch):
            for (yaw, tilt), v in views.items():
                if _trigger(s, v):
                    local = dict(field=m["field"], anchors={name: g})
                    x = directions.request(
                        local, name, yaw, tilt, factor * s["grid"] * s["width"]
                    )
                    meta = dict(
                        name=name,
                        stage=stage,
                        draw=draw,
                        yaw=yaw,
                        tilt=tilt,
                        probe_key=_key(m, x),
                    )
                    pending.append((x, meta, v))
        fresh = [(x, meta) for x, meta, _ in pending if meta["probe_key"] not in cache]
        for (_, meta), r in zip(fresh, take(fresh), strict=True):
            check(
                0 <= r["return"] <= 1
                and r["density"] == factor * s["width"] * s["grid"]
                and r["dx"] == r["dy"] == 0.5
                and 0 < r["hits"] <= r["density"] ** 2
                and 0 <= r["direct"] <= r["hits"]
                and r["window"] == r["direct"] / r["hits"],
                "Invalid refined cut grid",
            )
            cache[meta["probe_key"]] = r
        for _, meta, v in pending:
            r = cache[meta["probe_key"]]
            v["ret"].append(r["return"])
            v["win"].append(r["window"])


def _draw(name, stage, number, data):
    g, offsets, records, views = data
    statuses, failures = [], set()
    for v in views.values():
        status, cause = directions.decide(v["ret"], v["win"], [v["dark"]])
        statuses.append(status)
        if status == "fail":
            failures.update(cause.split(", "))
    status = (
        "fail" if failures else "unresolved" if "unresolved" in statuses else "pass"
    )
    return dict(
        name=name,
        stage=stage,
        draw=number,
        offsets=offsets,
        geometry=g,
        score=mean(r["score"] for r in records if r["role"] == "score"),
        min_return=min(v["ret"][-1] for v in views.values()),
        max_extinction=max(v["dark"] for v in views.values()),
        window=max(v["win"][-1] for v in views.values()),
        passed=status == "pass",
        status=status,
        coarse_pass=all(
            directions.decide(v["ret"][:1], v["win"][:1], [v["dark"]])[0] == "pass"
            for v in views.values()
        ),
        return_fail="return" in failures,
        window_fail="window" in failures,
        extinction_fail="extinction" in failures,
        refined=sum(len(v["ret"]) > 1 for v in views.values()),
    )


def _reduce(m, t, records, probes, progress, publish):
    s = m["cuts"]
    cache = {}
    for stage in STAGES:
        rows, samples = [], {}
        for name, center in candidates(m):
            batch = []
            for i in range(1 + s["draws"][stage]):
                progress(f"Cut grid · {stage} · {name} · {i}/{s['draws'][stage]}")
                offsets, g = perturb(m, stage, i, center)
                jobs = requests(m, stage, i, g)
                meta = [
                    tolerance._metadata(name, stage, i, j, _key(m, j)) for j in jobs
                ]
                observations = records(jobs, meta)
                batch.append((g, offsets, observations, _views(jobs, observations)))
            progress(f"Refine · {stage} · {name}")
            _refine(m, name, stage, batch, cache, probes)
            draws = [_draw(name, stage, i, item) for i, item in enumerate(batch)]
            samples[name] = draws
            t["cut_draws"].extend(draws)
            row = tolerance.summarize(s, "oec-n2", draws)
            row.update(
                lower=center[4],
                pavilion=center[2],
                nominal_status=draws[0]["status"],
                unresolved=sum(d["status"] == "unresolved" for d in draws[1:]),
                coarse_passes=sum(d["coarse_pass"] for d in draws[1:]),
                flips=sum(d["coarse_pass"] != d["passed"] for d in draws[1:]),
            )
            rows.append(row)
            t["cuts"].append(row)
            publish()
        if stage == "train":
            choices = tolerance.lock(rows)
        tolerance._finish(rows, samples, choices)
        publish()


def run(db, t, publish):
    def records(jobs, meta):
        obs = [
            _observe(a, j, rec)
            for a, j, rec in zip(meta, jobs, db.batch(jobs), strict=True)
        ]
        t["cut_records"].extend(obs)
        return obs

    def probes(plan):
        jobs = [x for x, _ in plan]
        for (_, meta), row in zip(plan, directions.batches(db, jobs), strict=True):
            t["probes"].append(dict(**meta, **row))
            yield row

    def progress(phase):
        db.phase = phase

    _reduce(db.manifest, t, records, probes, progress, publish)


def validate(m, t):
    """Reconstruct both choices and every directional refinement in protocol order."""
    records_iter = iter(t["cut_records"])
    probes_iter = iter(t["probes"])

    def consume(source, meta):
        row = next(source, None)
        check(
            row is not None and all(row.get(k) == v for k, v in meta.items()),
            "Missing cut observation or stream mismatch",
        )
        return row

    def records(jobs, meta):
        return [consume(records_iter, a) for a in meta]

    def probes(plan):
        return [consume(probes_iter, meta) for _, meta in plan]

    expected = dict(cut_draws=[], cuts=[])
    _reduce(m, expected, records, probes, lambda phase: None, lambda: None)
    check(
        next(records_iter, None) is None
        and next(probes_iter, None) is None
        and len({x["key"] for x in t["cut_records"]}) == sum(p["arcs"] for p in plan(m))
        and len({x["probe_key"] for x in t["probes"]}) == len(t["probes"]),
        "Duplicate cut observation",
    )
    for k, rows in expected.items():
        check(rows == t[k], f"Incorrect {k} reduction")
