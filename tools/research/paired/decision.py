"""Locked design comparison under shared manufacturing error and spectral noise."""

from itertools import product
from math import isfinite, sqrt
from random import Random
from statistics import mean

from ..certification import directions
from ..design import LIGHTS, SCALES, TOL, utility
from ..engine import check, digest
from ..firelab.protocol import LIMITS, encode, seed
from ..robustness.protocol import flags

RAW = ("decision_records", "probes", "decision_draws", "decision_pairs")
TABLES = ("decision", "pavilion", *RAW)
NAMES = ("oec-steep", "oec-n2")
POLICIES = ("standard", "keep-tir")
METHODS = (
    "reference",
    "standard-pool",
    "standard-score",
    "keep-tir-pool",
    "keep-tir-score",
)
HALVES = ("ref-standard", "ref-keep-tir")
ARC = ((-155, 8), (25, 0.1), (25, 8))


def settings(profile):
    width, draws, mirrors, lights, wlr, grid, partitions, trial, target = {
        "smoke": (12, 2, 2, 1, 256, 2, 2, [8, 8], [32, 16]),
        "pilot": (16, 8, 4, 2, 2048, 4, 4, [16, 8], [128, 64]),
        "overnight": (24, 64, 16, 3, 8192, 4, 4, [48, 16], [1024, 256]),
    }[profile]
    return dict(
        width=width,
        iid=draws,
        mirrors=mirrors,
        lights=list(LIGHTS[:lights]),
        wlr=wlr,
        grid=grid,
        partitions=partitions,
        trial=trial,
        target=target,
        density=2 * width * grid,
        limits=list(LIMITS),
        half_widths=list(TOL),
        scales=list(SCALES),
        guards=[[10, 2], [12.5, 0.1], [22.5, 8]][: 1 if profile == "smoke" else 3],
        indifference=0.001,
        bootstraps=10000 if profile == "overnight" else 500,
    )


def _poses(c):
    return [*ARC, *map(tuple, c["guards"])]


def plan(m):
    c = m["decision"]
    count = 2 * (c["iid"] + 2 * c["mirrors"])
    ng = len(c["guards"])
    nt = count * len(c["lights"]) * 2

    def cost(x):
        return x[0] + ng * x[1]

    return [
        dict(
            stage="Frozen pair · decision stability",
            arcs=nt * (1 + ng) * (1 + c["partitions"]),
            paths=nt
            * 6
            * c["width"] ** 2
            * (cost(c["target"]) + c["partitions"] * cost(c["trial"])),
            grids=count * len(_poses(c)),
            probes=count * len(_poses(c)) * c["density"] ** 2,
        )
    ]


def perturbations(m):
    """Never fold the matched sign diagnostic into the iid cohort."""
    c = m["decision"]
    for cohort, n in (("iid", c["iid"]), ("mirror", c["mirrors"])):
        for block in range(n):
            rng = Random(seed(m["master"], "paired-29-offsets", cohort, block))
            offsets = [round(rng.uniform(-x, x), 10) for x in c["half_widths"]]
            for sign in ([0] if cohort == "iid" else [-1, 1]):
                errors = offsets.copy()
                if sign:
                    errors[2] = sign * max(abs(errors[2]), 1e-10)
                yield dict(cohort=cohort, block=block, sign=sign), errors


def _groups(c):
    for light, guard in product(c["lights"], range(1 + len(c["guards"]))):
        for arm in ("reference", *POLICIES):
            yield dict(light=light, guard=guard, arm=arm)


def _jobs(m, tag, geometry, group):
    c = m["decision"]
    guard = group["guard"]
    yaw, tilt = c["guards"][guard - 1] if guard else (25, 8)
    ref = group["arm"] == "reference"
    # Equal-path comparisons share streams across cuts, mirrored signs and policies.
    # Reference halves use two separate streams disjoint from the trial films.
    for i in range(2 if ref else c["partitions"]):
        optics = (c["wlr"], 2 * c["width"]) if ref and i == 0 and not guard else None
        x = flags(
            m,
            "oec",
            group["light"],
            c["width"],
            c["target" if ref else "trial"][int(bool(guard))],
            "paired-29-decision",
            tag["cohort"],
            tag["block"],
            guard,
            "target" if ref else "trial",
            i,
            g=geometry,
            yaw=yaw,
            tilt=tilt,
            grid=c["grid"],
            optics=optics,
        )
        yield dict(x, roulette=POLICIES[i] if ref else group["arm"])


def _key(m, x):
    return digest(encode([m["binary"], x]).encode())


def _film(metrics, panes, guard):
    return dict(
        ext=[p["extinction"] for p in (panes[2:] if guard else panes)],
        spectral=[] if guard else [metrics["fire"], metrics["motion"]],
    )


def _record(tag, group, jobs, films, db):
    """Recover pooled outcomes on the same linear dispersive and frozen-index films."""
    import numpy as np

    guard = group["guard"]
    trial = []
    baseline = None
    for job, f in zip(jobs, films, strict=True):
        check(f["mask"] == films[0]["mask"], "Incompatible decision film masks")
        panes = f["panes"][2:] if guard else f["panes"]
        poses = [(job["yaw"], job["tilt"])] if guard else ARC
        for p, (yaw, tilt) in zip(panes, poses, strict=True):
            check(
                p["yaw"] == yaw
                and p["elevation"] == 90 - tilt
                and p["light"] == group["light"],
                "Unexpected decision view",
            )
        coarse = [[p["return"], p["window"]] for p in panes]
        check(
            baseline is None or coarse == baseline,
            "Decision geometry changed between films",
        )
        baseline = coarse
        trial.append(_film(f["metrics"], f["panes"], guard))
    x = np.mean([f["xyz"] for f in films], axis=0)
    v, panes = films[0]["arc"].evaluate(x)
    optical = (
        [films[0]["metrics"][k] for k in ("wlr", "spread")]
        if "optics" in jobs[0]
        else []
    )
    # A separate key column ties each native capture to the standard inventory.
    for i, (job, f) in enumerate(zip(jobs, films, strict=True)):
        yield dict(
            **tag,
            **group,
            piece=i,
            key=db.key(job),
            spp=job["spp"],
            policy=job["roulette"],
            hits=f["transport"]["surface_hits"],
            coarse=baseline,
            native=trial[i],
            pooled=_film(v, panes, guard) if i == 0 else None,
            optics=optical if i == 0 else [],
        )


def _check_film(q, guard):
    check(
        len(q["ext"]) == (1 if guard else 3)
        and all(0 <= v <= 1 for v in q["ext"])
        and len(q["spectral"]) == (0 if guard else 2)
        and all(isfinite(v) and v >= 0 for v in q["spectral"]),
        "Invalid decision film",
    )


def _decode(m, tag, geometry, rows):
    """Rebuild scores and gate inputs from individual films and pooled summaries."""
    c = m["decision"]
    scores = {k: [] for k in METHODS + HALVES}
    dark = {k: [0.0] * len(_poses(c)) for k in scores}
    costs = {k: 0 for k in scores}
    coarse = [None] * len(_poses(c))
    optics = {}
    for group in _groups(c):
        role, light, guard = group["arm"], group["light"], group["guard"]
        parts = []
        for i, x in enumerate(_jobs(m, tag, geometry, group)):
            r = next(rows, None)
            meta = dict(
                **tag,
                **group,
                key=_key(m, x),
                piece=i,
                spp=x["spp"],
                policy=x["roulette"],
            )
            check(
                r is not None
                and all(r[k] == v for k, v in meta.items())
                and r["hits"] > 0,
                "Missing or incorrect decision stream",
            )
            _check_film(r["native"], guard)
            if i == 0:
                _check_film(r["pooled"], guard)
                pooled = r["pooled"]
            else:
                check(r["pooled"] is None, "Unexpected pooled value")
            if "optics" in x:
                check(
                    len(r["optics"]) == 2 and all(0 <= v <= 1 for v in r["optics"]),
                    "Bad optical objective",
                )
                optics[light] = r["optics"]
            else:
                check(not r["optics"], "Repeated optical reference")
            idx = guard + 2 if guard else 0
            check(
                len(r["coarse"]) == len(r["native"]["ext"]),
                "Wrong directional view count",
            )
            for j, v in enumerate(r["coarse"], idx):
                check(
                    len(v) == 2
                    and all(0 <= z <= 1 for z in v)
                    and coarse[j] in (None, v),
                    "Inconsistent coarse directions",
                )
                coarse[j] = v
            parts.append(r)
        total = sum(r["hits"] for r in parts)
        if role == "reference":
            methods = [("reference", [pooled], total)]
            methods += [
                (k, [r["native"]], r["hits"])
                for k, r in zip(HALVES, parts, strict=True)
            ]
        else:
            methods = [
                (role + "-pool", [pooled], total),
                (role + "-score", [r["native"] for r in parts], total),
            ]
        for method, films, hits in methods:
            costs[method] += hits
            if not guard:
                scores[method].append(
                    mean(utility([*optics[light], *f["spectral"]]) for f in films)
                )
            for j, vals in enumerate(zip(*(f["ext"] for f in films), strict=True), idx):
                dark[method][j] = max(dark[method][j], mean(vals))
    return coarse, scores, dark, costs


def _grid_jobs(m, name, geometry):
    c = m["decision"]
    local = dict(field=m["field"], anchors={name: geometry})
    return [directions.request(local, name, y, a, c["density"]) for y, a in _poses(c)]


def _draws(m, tag, geometry, offsets, records, probes):
    c = m["decision"]
    coarse, scores, dark, costs = _decode(m, tag, geometry, records)
    fine = []
    for x in _grid_jobs(m, tag["name"], geometry):
        r = next(probes, None)
        meta = dict(
            **tag,
            probe_key=_key(m, x),
            density=c["density"],
            yaw=x["yaw"],
            tilt=90 - x["elevation"],
        )
        check(
            r is not None
            and all(r[k] == v for k, v in meta.items())
            and r["dx"] == r["dy"] == 0.5
            and 0 <= r["direct"] <= r["hits"] <= r["density"] ** 2
            and r["hits"] > 0
            and r["window"] == r["direct"] / r["hits"]
            and 0 <= r["return"] <= 1,
            "Invalid common decision probe",
        )
        fine.append([r["return"], r["window"]])
    k = min(range(len(fine)), key=lambda i: fine[i][0])
    for method in scores:
        statuses = [
            directions.decide([r0, r], [w0, w], [ext])[0]
            for (r0, w0), (r, w), ext in zip(coarse, fine, dark[method], strict=True)
        ]
        status = (
            "fail"
            if "fail" in statuses
            else "unresolved" if "unresolved" in statuses else "pass"
        )
        yield dict(
            **tag,
            method=method,
            geometry=geometry,
            offsets=offsets,
            score=mean(scores[method]),
            by_light=scores[method],
            status=status,
            coarse_return=min(x[0] for x in coarse),
            min_return=fine[k][0],
            worst_yaw=_poses(c)[k][0],
            worst_tilt=_poses(c)[k][1],
            face_return=min(
                x[0] for x, (_, a) in zip(fine, _poses(c), strict=True) if a == 0.1
            ),
            window=max(w for r, w in fine),
            extinction=max(dark[method]),
            hits=costs[method],
        )


def choice(a, b, gap, band):
    if "unresolved" in (a, b):
        return "unresolved"
    if a == b == "fail":
        return "neither"
    if a == b == "pass":
        return "tie" if abs(gap) <= band else "steep" if gap > 0 else "n2"
    return "steep" if a == "pass" else "n2"


def _pairs(c, tag, pair):
    for a, b in zip(*pair, strict=True):
        gap = a["score"] - b["score"]
        decision = choice(a["status"], b["status"], gap, c["indifference"])
        if a["method"] == "reference":
            ref, refgap, gates = decision, gap, (a["status"], b["status"])
        yield dict(
            **tag,
            method=a["method"],
            gap=gap,
            choice=decision,
            steep=a["status"],
            n2=b["status"],
            reference=ref,
            error=gap - refgap,
            return_gap=a["min_return"] - b["min_return"],
            face_gap=a["face_return"] - b["face_return"],
            disagreement=decision != ref,
            reversal={decision, ref} == {"steep", "n2"},
            gate_flip=gates != (a["status"], b["status"]),
            hits=a["hits"] + b["hits"],
        )


def _interval(m, x):
    """Resample whole paired blocks, retaining both cuts and every light together."""
    import numpy as np

    rng = np.random.default_rng(seed(m["master"], "paired-29-ci", len(x)))
    boot = rng.choice(x, (m["decision"]["bootstraps"], len(x))).mean(axis=1)
    return [float(v) for v in np.quantile(boot, [0.025, 0.975])]


def _summary(m, t):
    pairs = t["decision_pairs"]
    iid = {
        k: [r for r in pairs if r["cohort"] == "iid" and r["method"] == k]
        for k in METHODS + HALVES
    }
    half_changes = sum(
        a["choice"] != b["choice"]
        for a, b in zip(*(iid[k] for k in HALVES), strict=True)
    )
    for method in METHODS:
        rows = iid[method]
        gaps = [r["gap"] for r in rows]
        returns = [r["return_gap"] for r in rows]
        lo, hi = _interval(m, gaps)
        rl, rh = _interval(m, returns)
        deltas = [
            int(a["disagreement"]) - int(b["disagreement"])
            for a, b in zip(rows, iid["standard-score"], strict=True)
        ]
        dl, dh = _interval(m, deltas)
        t["decision"].append(
            dict(
                method=method,
                n=len(rows),
                gap=mean(gaps),
                lo=lo,
                hi=hi,
                near_ties=sum(r["choice"] == "tie" for r in rows),
                steep_wins=sum(r["choice"] == "steep" for r in rows),
                n2_wins=sum(r["choice"] == "n2" for r in rows),
                neither=sum(r["choice"] == "neither" for r in rows),
                disagreements=sum(r["disagreement"] for r in rows),
                reversals=sum(r["reversal"] for r in rows),
                gate_flips=sum(r["gate_flip"] for r in rows),
                rmse=sqrt(mean(r["error"] ** 2 for r in rows)),
                steep_pass=sum(r["steep"] == "pass" for r in rows),
                n2_pass=sum(r["n2"] == "pass" for r in rows),
                unresolved=sum(r["choice"] == "unresolved" for r in rows),
                return_gap=mean(returns),
                return_lo=rl,
                return_hi=rh,
                face_gap=mean(r["face_gap"] for r in rows),
                disagreement_delta=mean(deltas),
                delta_lo=dl,
                delta_hi=dh,
                half_changes=half_changes,
                hits=mean(r["hits"] for r in rows),
            )
        )
    for name in NAMES:
        rows = [
            r
            for r in t["decision_draws"]
            if r["cohort"] == "mirror"
            and r["method"] == "reference"
            and r["name"] == name
        ]
        neg, pos = ([r for r in rows if r["sign"] == s] for s in (-1, 1))
        delta = [
            b["min_return"] - a["min_return"] for a, b in zip(neg, pos, strict=True)
        ]
        lo, hi = _interval(m, delta)
        t["pavilion"].append(
            dict(
                name=name,
                n=len(delta),
                negative_pass=sum(r["status"] == "pass" for r in neg),
                positive_pass=sum(r["status"] == "pass" for r in pos),
                return_delta=mean(delta),
                lo=lo,
                hi=hi,
            )
        )


def _acquire(db, t, tag, g):
    m = db.manifest
    groups = [
        (group, list(_jobs(m, tag, g, group))) for group in _groups(m["decision"])
    ]
    films = iter(db.batch(x for _, jobs in groups for x in jobs))
    for group, jobs in groups:
        t["decision_records"].extend(
            _record(tag, group, jobs, [next(films) for _ in jobs], db)
        )
    jobs = _grid_jobs(m, tag["name"], g)
    for x, r in zip(jobs, directions.batches(db, jobs), strict=True):
        t["probes"].append(
            dict(
                **tag, probe_key=db.key(x), yaw=x["yaw"], tilt=90 - x["elevation"], **r
            )
        )


def _reduce(m, t, db=None, publish=None):
    # Append each draw's inputs before consuming its rows. In validation mode
    # the same iterators consume the complete pre-existing inventory.
    records, probes = iter(t["decision_records"]), iter(t["probes"])
    for tag, offsets in perturbations(m):
        pair = []
        for name in NAMES:
            g = [
                round(x + d, 10)
                for x, d in zip(m["anchors"][name], offsets, strict=True)
            ]
            meta = dict(**tag, name=name)
            if db is not None:
                db.phase = f"Decisions · {tag['cohort']} · {tag['block']+1} · {name}"
                _acquire(db, t, meta, g)
            rows = list(_draws(m, meta, g, offsets, records, probes))
            pair.append(rows)
            t["decision_draws"].extend(rows)
        t["decision_pairs"].extend(_pairs(m["decision"], tag, pair))
    check(
        next(records, None) is None and next(probes, None) is None,
        "Extra decision measurements",
    )
    _summary(m, t)
    if publish:
        publish()


def run(db, t, publish):
    _reduce(db.manifest, t, db, publish)


def validate(m, t):
    expected = {k: [] for k in TABLES}
    budget = plan(m)[0]
    for table, key, cost in (
        ("decision_records", "key", "arcs"),
        ("probes", "probe_key", "grids"),
    ):
        expected[table] = t[table]
        check(
            len({r[key] for r in t[table]}) == len(t[table]) == budget[cost],
            "Duplicate or missing decision measurements",
        )
    _reduce(m, expected)
    for k in TABLES:
        check(t[k] == expected[k], "Incorrect paired reduction " + k)
