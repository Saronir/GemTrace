"""Separate support restrictions, search trajectories and independent confirmation."""

from math import sqrt
from statistics import mean, stdev

from ..design import DOMAINS, OBJECTIVES, aggregate, preference, search
from ..engine import check
from .protocol import LIGHTS, LIMITS, PROFILES, scene_flags

COMMON = (0.40, 0.85)


def run_lower(db, results, publish):
    m = db.manifest
    s = PROFILES[m["profile"]]

    def evaluate(f, geoms, tag, block, lights, repeats):
        training = tag == "training"
        n = s.train if training else s.confirm
        side = (12 if s.side == 12 else 16) if training else s.side
        probe = (
            (max(512, s.wlr // 4), max(16, s.grid // 2))
            if training
            else (s.wlr, s.grid)
        )
        xs = [
            scene_flags(f, g, l, side, n, (m["master"], tag, block, l, i), optics=probe)
            for g in geoms
            for l in lights
            for i in range(repeats)
        ]
        data = db.batch(xs)
        step = len(lights) * repeats
        out = []
        for start in range(0, len(xs), step):
            v = [r["metrics"] for r in data[start : start + step]]
            row = aggregate(v, LIMITS)
            row.update(
                {
                    name: mean(z[name] for z in v)
                    for name in (*OBJECTIVES, "return", "extinction", "window")
                }
            )
            row["scores"] = [
                mean(z["score"] for z in v[j::repeats]) for j in range(repeats)
            ]
            out.append(row)
        return out

    # All geometry except the projected lower-half fraction stays fixed.
    for kind, anchors in m["specimens"].items():
        for f, g in anchors.items():
            db.phase = f"Lower halves · {kind} {f}"
            gs = [(*g[:4], v, g[5]) for v in s.lengths]
            lo, hi = DOMAINS[f][4]
            panel = evaluate(f, gs, "slice", 0, LIGHTS, s.validation)
            for i, (geom, row) in enumerate(zip(gs, panel, strict=True)):
                row.update(
                    id=i,
                    specimen=kind,
                    family=f,
                    geometry=geom,
                    lower=geom[4],
                    inside=lo <= geom[4] <= hi,
                )
            best_in = min((r for r in panel if r["inside"]), key=preference)
            best = min(panel, key=preference)
            for row in panel:
                diff = [x - y for x, y in zip(row["scores"], best_in["scores"])]
                row.update(
                    delta=mean(diff),
                    paired_se=stdev(diff) / sqrt(len(diff)) if len(diff) > 1 else None,
                    best_inside=row is best_in,
                    best=row is best,
                )
                results["lower"].append(row)
            publish()

    for f in DOMAINS:
        for b in range(s.starts):
            selected = []
            for domain in ("original", "shared"):
                starts = []
                for method in ("random", "nsga2"):
                    db.phase = f"{f} · {domain} {method} {b + 1}/{s.starts}"

                    def measure(batch, f=f, b=b):
                        return evaluate(
                            f, [r["geometry"] for r in batch], "training", b, LIGHTS, 1
                        )

                    hist, win = search(
                        f,
                        method,
                        m["master"],
                        b,
                        s.population,
                        s.generations,
                        measure,
                        lower_bounds=COMMON if domain == "shared" else None,
                    )
                    starts.append([r["geometry"] for r in hist[: s.population]])
                    desc = {"family": f, "domain": domain, "method": method, "block": b}
                    for r in hist:
                        results["proposals"].append(
                            dict(
                                **desc,
                                proposal=r["id"],
                                generation=r["gen"],
                                lower=r["geometry"][4],
                                geometry=r["geometry"],
                                rank=r["rank"],
                                score=r["score"],
                                failures=r["failures"],
                                violation=r["violation"],
                                **{k: r[k] for k in OBJECTIVES},
                            )
                        )
                    selected.append((desc, win))
                check(starts[0] == starts[1], "Initial search populations differ")
            # Neither held-out scenes nor the slice results feed the optimizer.
            held = evaluate(
                f,
                [r["geometry"] for _, r in selected],
                "confirmation",
                b,
                LIGHTS,
                s.validation,
            )
            lo, hi = DOMAINS[f][4]
            for (desc, win), test in zip(selected, held, strict=True):
                g = win["geometry"]
                results["restarts"].append(
                    dict(
                        **desc,
                        geometry=g,
                        lower=g[4],
                        inside=lo <= g[4] <= hi,
                        train_score=win["score"],
                        train_failures=win["failures"],
                        generation=win["gen"],
                        evaluations=s.population * s.generations,
                        **test,
                    )
                )
            results["contrasts"].extend(contrasts(results["restarts"][-4:]))
            publish()


def contrasts(group):
    """Match within one independent restart. The units are entire selected designs."""
    arms = {(r["domain"], r["method"]): r for r in group}
    check(
        len(arms) == 4 and len({(r["block"], r["family"]) for r in group}) == 1,
        "Unmatched restart",
    )
    pairs = [
        ("shared − original", m, arms["shared", m], arms["original", m])
        for m in ("random", "nsga2")
    ]
    pairs.extend(
        ("NSGA-II − random", d, arms[d, "nsga2"], arms[d, "random"])
        for d in ("original", "shared")
    )
    for effect, arm, a, b in pairs:
        diff = [x - y for x, y in zip(a["scores"], b["scores"], strict=True)]
        delta = a["score"] - b["score"]
        check(abs(mean(diff) - delta) < 1e-12, "Bad validation pairing")

        def rank_tuple(r):
            return (r["failures"], r["violation"], -r["score"])

        verdict = int(rank_tuple(a) < rank_tuple(b)) - int(
            rank_tuple(b) < rank_tuple(a)
        )
        yield {
            "family": a["family"],
            "block": a["block"],
            "effect": effect,
            "arm": arm,
            "delta": delta,
            "lower_pp": (a["lower"] - b["lower"]) * 100,
            "paired_se": stdev(diff) / sqrt(len(diff)) if len(diff) > 1 else None,
            "both_feasible": (a["failures"] == b["failures"] == 0),
            "verdict": verdict,
            "same_geometry": a["geometry"] == b["geometry"],
            "left": a["geometry"],
            "right": b["geometry"],
        }
