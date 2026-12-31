"""Freeze fresh optimizers, separate numerical failures and vary the decision rule."""

from statistics import mean

from ..design import aggregate, search, violation
from ..engine import check
from .protocol import (
    BOUNDS,
    FIXED,
    LIGHTS,
    LIMITS,
    METHODS,
    OBJECTIVES,
    PROFILES,
    SCALES,
    flags,
    probes,
    stages,
)


def panels(db, out, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]
    for name, geom in FIXED.items():
        out["designs"].append(
            dict(
                name=name,
                family=name.split("-")[0],
                geometry=geom,
                method="fixed",
                block=None,
                training_pass=None,
            )
        )

    for family in ("oec", "round"):
        for b in range(s.starts):
            initial = None

            def evaluate(batch, family=family, b=b):
                xs = [
                    flags(
                        m,
                        family,
                        light,
                        16,
                        s.train,
                        "train",
                        family,
                        b,
                        geometry=u["geometry"],
                        optics=(max(512, s.wlr // 4), max(16, s.dispersion // 2)),
                    )
                    for u in batch
                    for light in LIGHTS
                ]
                rows = [r["metrics"] for r in db.batch(xs)]
                step = len(LIGHTS)
                return [aggregate(rows[i : i + step], LIMITS) for i in range(0, len(rows), step)]

            for method in METHODS:
                name = f"{family}-{method}-{b}"
                db.phase = "Search · " + name
                history, winner = search(
                    family,
                    method,
                    m["master"],
                    b,
                    s.population,
                    s.generations,
                    evaluate,
                    lower_bounds=BOUNDS,
                )
                first = [r["geometry"] for r in history[: s.population]]
                check(initial is None or initial == first, "Unequal initial populations")
                initial = first
                out["designs"].append(
                    dict(
                        name=name,
                        family=family,
                        geometry=winner["geometry"],
                        method=method,
                        block=b,
                        training_pass=winner["failures"] == 0,
                    )
                )
                for r in history:
                    out["proposals"].append(
                        dict(
                            name=name,
                            selected=r is winner,
                            **{
                                k: r[k]
                                for k in (
                                    "id",
                                    "gen",
                                    "geometry",
                                    "obj",
                                    "score",
                                    "failures",
                                    "violation",
                                    "rank",
                                )
                            },
                        )
                    )
            publish()


def gate(r):
    return {
        "return_fail": r["return"] < LIMITS[0],
        "extinction_fail": r["extinction"] > LIMITS[1],
        "window_fail": r["window"] > LIMITS[2],
    }


def evaluate_panel(db, out, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]
    directional = {}
    # Batch across geometries at a single density. Otherwise every worker but
    # one would wait through the 768 by 768 probe at the end of each wave.
    for w, k in probes(s):
        db.phase = f"Directional probes · {w} × {k}"
        jobs = [
            flags(m, r["name"], "studio", w, 8, "probe", r["name"], geometry=r["geometry"], grid=k)
            for r in out["designs"]
        ]
        for item, x in zip(out["designs"], db.batch(jobs), strict=True):
            name = item["name"]
            z = x["directional"]
            old = directional.setdefault(name, {}).setdefault(w * k, z)
            check(all(abs(old[q] - z[q]) < 1e-11 for q in z), "Equal probe densities disagree")
            out["probes"].append(
                dict(
                    name=name,
                    width=w,
                    grid=k,
                    density=w * k,
                    **z,
                    window_pass=z["window"] <= LIMITS[2],
                    return_pass=z["return"] >= LIMITS[0],
                )
            )
        publish()
    for item in out["designs"]:
        name, g = item["name"], item["geometry"]
        resolved = directional[name]
        dense = resolved[max(resolved)]
        dense_ok = dense["window"] <= LIMITS[2] and dense["return"] >= LIMITS[0]
        db.phase = "Confirmation · " + name
        for label, (w, n, count) in stages(s).items():
            # Common random numbers pair designs and the first four settings.
            # The audit has its own independent exposure bank.
            role = "audit" if label == "audit" else "selection"
            jobs = [
                flags(m, name, l, w, n, role, i, geometry=g, optics=(s.wlr, s.dispersion))
                for i in range(count)
                for l in LIGHTS
            ]
            rows = []
            for j, x in enumerate(db.batch(jobs)):
                r = x["metrics"]
                check(
                    all(abs(r[q] - v) < 1e-11 for q, v in resolved[w * 2].items()),
                    "Deterministic probes changed with lighting or sample count",
                )
                failures = gate(r)
                passed = not any(failures.values())
                check(passed == (violation(r, LIMITS) == 0), "Constraint mismatch")
                row = dict(
                    name=name,
                    stage=label,
                    width=w,
                    spp=n,
                    repeat=j // len(LIGHTS),
                    light=LIGHTS[j % len(LIGHTS)],
                    passed=passed,
                    **failures,
                    **{k: r[k] for k in (*OBJECTIVES, "score", "return", "window", "extinction")},
                )
                rows.append(row)
                out["observations"].append(row)
            ok = all(r["passed"] for r in rows)
            transformed = [
                mean(r[k] / (r[k] + scale) for r in rows)
                for k, scale in zip(OBJECTIVES, SCALES, strict=True)
            ]
            check(
                abs(mean(transformed) - mean(r["score"] for r in rows)) < 1e-12, "Utility mismatch"
            )
            out["feasibility"].append(
                dict(
                    name=name,
                    stage=label,
                    width=w,
                    spp=n,
                    cases=len(rows),
                    failed=sum(not r["passed"] for r in rows),
                    passed=ok,
                    **{q: sum(r[q] for r in rows) for q in gate(rows[0])},
                    min_return=min(r["return"] for r in rows),
                    max_extinction=max(r["extinction"] for r in rows),
                    max_window=max(r["window"] for r in rows),
                    dense_pass=dense_ok,
                    guarded=ok and dense_ok,
                    eligible=dense_ok and not any(r["extinction_fail"] for r in rows),
                    components=transformed,
                    score=mean(transformed),
                )
            )
        publish()


def weight_grid(d):
    """Enumerate barycentric points, including faces and the four vertices."""
    for a in range(d + 1):
        for b in range(d - a + 1):
            for c in range(d - a - b + 1):
                yield "simplex", (a / d, b / d, c / d, (d - a - b - c) / d)
    for i in range(41):
        p = i / 40
        yield "motion", ((1 - p) / 3, (1 - p) / 3, (1 - p) / 3, p)


def utility(row, weights):
    return sum(a * b for a, b in zip(row["components"], weights, strict=True))


def choose(select, audit, weights):
    """Lock by selection utility. Never fall through to a different winner on audit failure."""
    check(set(select) == set(audit), "Missing audit")
    ranked = sorted(
        (k for k in select if select[k]["eligible"]),
        key=lambda k: (-utility(select[k], weights), k),
    )
    held = [utility(v, weights) for v in audit.values() if v["eligible"]]
    winner = ranked[0] if ranked else None
    top = utility(select[winner], weights) if ranked else None
    confirmed = audit[winner]["eligible"] if ranked else None
    score = utility(audit[winner], weights) if ranked else None
    return dict(
        winner=winner,
        eligible=len(ranked),
        selected_score=top,
        gap=top - utility(select[ranked[1]], weights) if len(ranked) > 1 else None,
        audit_pass=confirmed,
        audit_score=score,
        regret=max(held) - score if confirmed else None,
    )


def sensitivity(out, s):
    rows = {(r["name"], r["stage"]): r for r in out["feasibility"]}
    for f in ("oec", "round"):
        items = [r for r in out["designs"] if r["family"] == f]
        for method in METHODS:
            selected = [r for r in items if r["method"] == method]
            # The statistical unit is the independent restart, never a window probe.
            for label in ("training", "screen", "select", "guarded", "dense"):

                def accepted(r, label=label):
                    if label == "training":
                        return r["training_pass"]
                    if label in ("guarded", "dense"):
                        return rows[r["name"], "select"][
                            "guarded" if label == "guarded" else "eligible"
                        ]
                    return rows[r["name"], label]["passed"]

                held = [rows[r["name"], "audit"]["eligible"] for r in selected]
                accepted_ids = [i for i, r in enumerate(selected) if accepted(r)]
                out["transitions"].append(
                    dict(
                        family=f,
                        method=method,
                        gate=label,
                        starts=len(held),
                        accepted=len(accepted_ids),
                        false_accept=sum(not held[i] for i in accepted_ids),
                        false_reject=sum(v and i not in accepted_ids for i, v in enumerate(held)),
                    )
                )
        for scope in ("fixed", "all"):
            names = [r["name"] for r in items if scope == "all" or r["method"] == "fixed"]
            select, audit = ({k: rows[k, stage] for k in names} for stage in ("select", "audit"))
            for kind, weights in weight_grid(s.divisions):
                out["weights"].append(
                    dict(
                        family=f,
                        scope=scope,
                        kind=kind,
                        **dict(zip(OBJECTIVES, weights, strict=True)),
                        **choose(select, audit, weights),
                    )
                )
