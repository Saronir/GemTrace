"""Profile the lower-half dimension. Keep geometry, search and seed effects separate."""

from ..design import OBJECTIVES, aggregate, search
from ..engine import check
from ..firelab.protocol import seed
from .protocol import ANCHORS, LIMITS, METHODS, PROFILES, flags


def grade(db, t, family, items, stage, block=None):
    m = db.manifest
    s = PROFILES[m["profile"]]
    train = stage == "training"
    reps = 1 if train else s.repeats
    width = min(16, s.width) if train else s.width
    samples = s.train if train else s.confirm
    optics = (max(256, s.wlr // 4) if train else s.wlr, width if train else width * 2)
    # Same streams for all geometries in a stage and block, including both searches.
    jobs = [
        flags(
            m,
            family,
            light,
            width,
            samples,
            stage,
            family,
            block,
            i,
            g=g,
            optics=optics,
        )
        for _, g in items
        for i in range(reps)
        for light in s.rigs
    ]
    x = db.batch(jobs)
    out = []
    count = reps * len(s.rigs)
    for j, (name, g) in enumerate(items):
        obs = []
        for h, record in enumerate(x[j * count : (j + 1) * count]):
            v = record["metrics"]
            obs.append(v)
            if not train:
                t["observations"].append(
                    dict(
                        name=name,
                        stage=stage,
                        repeat=h // len(s.rigs),
                        light=s.rigs[h % len(s.rigs)],
                        **{
                            k: v[k]
                            for k in (
                                *OBJECTIVES,
                                "score",
                                "window",
                                "return",
                                "extinction",
                            )
                        },
                    )
                )
        a = aggregate(obs, LIMITS)
        a.update(
            max_window=max(v["window"] for v in obs),
            min_return=min(v["return"] for v in obs),
            max_extinction=max(v["extinction"] for v in obs),
        )
        out.append(a)
    return out


def sweep(db, t, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]
    for family in ("oec", "round"):
        for anchor, g in ANCHORS.items():
            if anchor.split("-")[0] != family:
                continue
            for length in sorted({*s.fixed, g[4]}):
                t["designs"].append(
                    {
                        "name": f"{anchor}-{length:.10f}",
                        "family": family,
                        "source": anchor,
                        "method": "fixed",
                        "block": None,
                        "lower": length,
                        "geometry": (*g[:4], length, g[5]),
                    }
                )
        for length in s.lengths:
            db.phase = f"Search · {family} · {length:.1%}"
            for block in range(s.starts):
                first = None
                for method in METHODS:
                    label = f"{family}-{method}-{length:.3f}-{block}"

                    def evaluate(batch, family=family, block=block):
                        return grade(
                            db,
                            t,
                            family,
                            [(str(x["id"]), x["geometry"]) for x in batch],
                            "training",
                            block,
                        )

                    history, win = search(
                        family,
                        method,
                        seed(m["master"], "profile"),
                        block,
                        s.population,
                        s.generations,
                        evaluate,
                        lower_bounds=(length, length),
                    )
                    starts = [x["geometry"] for x in history[: s.population]]
                    check(
                        first is None or starts == first,
                        "First populations no longer paired",
                    )
                    first = starts
                    for x in history:
                        check(x["geometry"][4] == length, "Lower-half coordinate drift")
                        t["proposals"].append(
                            dict(
                                name=label,
                                selected=x["id"] == win["id"],
                                **{
                                    k: v
                                    for k, v in x.items()
                                    if k not in ("crowd", "u")
                                },
                            )
                        )
                    t["designs"].append(
                        {
                            "name": label,
                            "family": family,
                            "source": "profile",
                            "method": method,
                            "block": block,
                            "lower": length,
                            "geometry": win["geometry"],
                        }
                    )
            publish()

        cuts = [d for d in t["designs"] if d["family"] == family]
        for stage in ("select", "audit"):
            db.phase = f"Independent {stage} · {family}"
            for i in range(0, len(cuts), 6):
                group = cuts[i : i + 6]
                scores = grade(
                    db, t, family, [(r["name"], r["geometry"]) for r in group], stage
                )
                for item, row in zip(group, scores, strict=True):
                    item[stage] = row
                publish()
        profile = [d for d in cuts if d["method"] != "fixed"]

        def key(d, stage):
            r = d[stage]
            return r["failures"], r["violation"], -r["score"], d["name"]

        pools = [
            ("length", x, [d for d in profile if d["lower"] == x]) for x in s.lengths
        ]
        pools.extend(
            [
                ("shared", None, [d for d in profile if d["lower"] >= 0.4]),
                ("short", None, [d for d in profile if d["lower"] < 0.4]),
                ("overall", None, profile),
            ]
        )
        for scope, length, pool in pools:
            pick = min(pool, key=lambda d: key(d, "select"))
            ranked = sorted(pool, key=lambda d: key(d, "audit"))
            best = ranked[0]
            ok = pick["select"]["failures"] == 0 and pick["audit"]["failures"] == 0
            t["decisions"].append(
                {
                    "family": family,
                    "scope": scope,
                    "lower": length,
                    "name": pick["name"],
                    "geometry": pick["geometry"],
                    "audit_rank": ranked.index(pick) + 1,
                    "pool_size": len(pool),
                    "direction_select": None,
                    "direction_audit": None,
                    "eligible": None,
                    "selected_pass": not pick["select"]["failures"],
                    "audit_pass": not pick["audit"]["failures"],
                    "selected_score": pick["select"]["score"],
                    "audit_score": pick["audit"]["score"],
                    "audit_best": best["name"],
                    "regret": best["audit"]["score"] - pick["audit"]["score"]
                    if ok
                    else None,
                }
            )
            if length is None:
                continue
            for block in range(s.starts):
                a, b = [
                    next(
                        d for d in pool if d["block"] == block and d["method"] == method
                    )
                    for method in METHODS
                ]
                x, y = a["audit"], b["audit"]
                t["pairs"].append(
                    {
                        "family": family,
                        "lower": length,
                        "block": block,
                        "random": a["name"],
                        "nsga2": b["name"],
                        "same": a["geometry"] == b["geometry"],
                        "random_pass": not x["failures"],
                        "nsga2_pass": not y["failures"],
                        "delta": y["score"] - x["score"]
                        if not (x["failures"] or y["failures"])
                        else None,
                    }
                )
        publish()
