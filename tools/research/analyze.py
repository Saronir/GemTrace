"""Check all study tables. Estimate uncertainty by resampling complete paired scenes."""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean

import numpy as np
from scipy.stats import beta, kendalltau, t

from .design import (
    CONTROLS,
    METHODS,
    NAMES,
    OBJECTIVES,
    SCALES,
    aggregate,
    manufacture,
    preference,
    rank,
    scenario,
    utility,
    violation,
)
from .engine import arguments, atomic, check, digest
from .run import REPEATS, save

METRICS = (
    *OBJECTIVES,
    "score",
    "return",
    "extinction",
    "window",
    "brightness",
    "index_spread",
    "index_score",
    "wlr_se",
    "mass_ct",
)


def lower(s, n, alpha=0.05):
    if not 0 <= s <= n or not 0 < alpha < 1 or n < 1:
        raise ValueError("Invalid binomial inputs")
    return float(beta.ppf(alpha, s, n - s + 1)) if s else 0.0


def volume(points):
    """Exact union of origin-anchored boxes via distinct-coordinate slicing."""
    if not points:
        return 0.0
    if len(points[0]) == 1:
        return max(x[0] for x in points)
    if len(points[0]) == 2:
        area = top = 0.0
        for x, y in sorted(points, reverse=True):
            if y > top:
                area += x * (y - top)
                top = y
        return area
    total = last = 0.0
    for cut in sorted({x[0] for x in points}):
        total += (cut - last) * volume([x[1:] for x in points if x[0] >= cut])
        last = cut
    return total


def paired(x, y, draws):
    d = x - y
    n = len(d)
    delta = float(d.mean())
    se = float(d.std(ddof=1) / math.sqrt(n))
    indep = float(math.sqrt((x.var(ddof=1) + y.var(ddof=1)) / n))
    boot = np.quantile(d[draws].mean(axis=1), [0.025, 0.975])
    half = float(t.ppf(0.975, n - 1)) * se
    return {
        "delta": delta,
        "se": se,
        "independent_se": indep,
        "t_low": delta - half,
        "t_high": delta + half,
        "low": float(boot[0]),
        "high": float(boot[1]),
    }


def read(path):
    with path.open(newline="") as f:
        yield from csv.DictReader(f)


def close(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-12)


def array(group, k):
    return np.array([r[k] for r in group], float)


def verify(out, cfg, lock):
    groups = defaultdict(list)
    designs = {r["design"]: r for r in read(out / "candidates.csv")}
    pop, gens, blocks, nt, ns, na, nr = cfg["sizes"]
    check(len(designs) == 2 * 3 * blocks * pop * gens, "Candidate count")
    check(
        len(lock) == 8
        and {(r["family"], r["method"]) for r in lock}
        == {(f, m) for f in CONTROLS for m in (*METHODS, "control")},
        "Lock contents",
    )
    for r in lock:
        if r["method"] == "control":
            check(tuple(r[k] for k in NAMES) == CONTROLS[r["family"]], "Wrong control")
            designs[r["design"]] = r
        else:
            check(all(close(r[k], designs[r["design"]][k]) for k in NAMES), "Lock geometry")
    panes = read(out / "panes.csv")
    sweeps = read(out / "sweeps.csv")
    counts = Counter()
    keys = set()
    paths = unique_paths = 0
    max_close = max_residual = 0.0
    valid = {
        "screen": "screen",
        "select": "select",
        "matched": "screen",
        "audit": "audit",
        "stress": "audit",
    }
    for idx, r in enumerate(read(out / "runs.csv")):
        st, l, d = r["stage"], r["level"], r["design"]
        info = designs[d]
        if st == "repeat":
            check(l in REPEATS and info["method"] == "control", "Repeat")
        else:
            check(l == valid[st], "Fidelity")
        check(
            int(r["run"]) == idx and r["family"] == info["family"] and r["method"] == info["method"],
            "Identity",
        )
        block, i = int(r["block"]), int(r["i"])
        check(block == (int(info["block"]) if st == "screen" else 0), "Wrong block")
        sc = scenario(cfg["seed"], "audit" if st == "matched" else st, block, i)
        if st == "repeat":
            sc.update(light="studio", rotation=0.0, observer=15.0, yaw=25.0, offsets=[0.0] * 6)
        check(
            sc["light"] == r["light"]
            and all(close(sc[k], r[k]) for k in ("yaw", "observer", "rotation", "seed")),
            "Scenario mismatch",
        )
        geom = tuple(float(info[k]) for k in NAMES)
        check(
            all(
                close(v, r[k]) and close(o, r["delta_" + k]) and close(a, r["made_" + k])
                for k, v, o, a in zip(NAMES, geom, sc["offsets"], manufacture(geom, sc), strict=True)
            ),
            "Tolerance mismatch",
        )
        spec = cfg["levels"][l]
        key = digest(
            json.dumps([cfg["binary"], arguments(r["family"], geom, spec, sc)], sort_keys=True).encode()
        )
        check(r["key"] == key, "Wrong renderer inputs")
        for k in METRICS + ("violation", "strict_violation", "paths", "closure", "residual"):
            r[k] = float(r[k])
            check(math.isfinite(r[k]) and r[k] >= 0, "Bad measure")
        check(
            close(r["score"], utility([r[k] for k in OBJECTIVES]))
            and close(r["violation"], violation(r, cfg["limits"]))
            and close(r["strict_violation"], violation(r, cfg["strict"])),
            "Score or eligibility",
        )
        check(r["closure"] < 1e-9 and r["paths"] == 6 * spec[0] ** 2 * spec[1], "Path accounting")
        p = [next(panes) for _ in range(3)]
        w = [next(sweeps) for _ in range(5)]
        check(
            all(int(q["run"]) == idx for q in p + w) and [float(q["tilt"]) for q in p] == [-8, 0, 8],
            "Incomplete views",
        )
        for k, source, s in [
            ("fire", "fire", p),
            ("motion", "motion", p[1:]),
            ("spread", "opt_forward", p),
            ("index_spread", "opt_index_forward", p),
        ]:
            v = array(s, source)
            check(close(0.75 * v.mean() + 0.25 * v.min(), r[k]), "Pane score")
        check(
            close(array(p + w, "window").max(), r["window"])
            and all(close(array(p, k).mean(), r[k]) for k in ("return", "extinction", "brightness")),
            "Pane constraint",
        )
        counts[st] += 1
        paths += int(r["paths"])
        if key not in keys:
            unique_paths += int(r["paths"])
        keys.add(key)
        max_close = max(max_close, r["closure"])
        max_residual = max(max_residual, r["residual"])
        group = groups[st, l, d]
        check(len(group) == i, "Missing or duplicate scenario")
        group.append(r)
    check(next(panes, None) is None and next(sweeps, None) is None, "Extra views")

    def get(st, d, n, l=None):
        v = groups[st, l or valid[st], d]
        check(len(v) == n, "Wrong number of scenarios for " + st + " " + d)
        return v

    def compare(r, meas):
        check(
            all(close(r[k], meas[k]) for k in ("score", "violation", "failures", "n")), "Wrong aggregate"
        )
        check(
            all(close(v, r[k]) for k, v in zip(OBJECTIVES, meas["obj"], strict=True)), "Wrong objective"
        )

    pool = defaultdict(list)
    for d, r in designs.items():
        if r["method"] == "control":
            continue
        agg = aggregate(get("screen", d, nt), cfg["limits"])
        compare(r, agg)
        pool[r["family"], r["method"], int(r["block"])].append(dict(id=int(r["id"]), design=d, **agg))
    blocks_out = []
    winners = set()
    for (family, method, b), rows in pool.items():
        check(len(rows) == pop * gens, "Unbalanced budget")
        winner = min(rows, key=preference)["design"]
        winners.add(winner)
        front = [r for r in rank(rows) if r["rank"] == 0 and not r["failures"]]
        check(
            all(
                int(designs[r["design"]]["rank"]) == r["rank"]
                and int(designs[r["design"]]["winner"]) == (r["design"] == winner)
                for r in rows
            ),
            "Rank or winner mismatch",
        )
        hv = volume([tuple(v / (v + s) for v, s in zip(r["obj"], SCALES, strict=True)) for r in front])
        blocks_out.append(
            {
                "family": family,
                "method": method,
                "block": b,
                "n": len(rows),
                "feasible": sum(not r["failures"] for r in rows),
                "front": len(front),
                "hypervolume": hv,
                "winner": winner,
            }
        )
    selected = defaultdict(list)
    for r in read(out / "shortlist.csv"):
        d = r["design"]
        winners.remove(d)
        agg = aggregate(get("select", d, ns), cfg["limits"])
        compare(r, agg)
        check(int(r["chosen"]) == any(q["design"] == d for q in lock), "Bad selection")
        selected[designs[d]["family"], designs[d]["method"]].append(
            dict(id=int(designs[d]["block"]), design=d, **agg)
        )
    check(not winners, "Missing shortlist")
    for r in lock:
        d = r["design"]
        if r["method"] != "control":
            check(
                min(selected[r["family"], r["method"]], key=preference)["design"] == d,
                "Failed lock check",
            )
        else:
            for level in REPEATS:
                get("repeat", d, nr, level)
        get("audit", d, na)
        get("stress", d, nr)
        get("matched", d, min(na, ns * 2))
    check(
        counts
        == {
            "screen": 6 * blocks * pop * gens * nt,
            "select": 6 * blocks * ns,
            "audit": 8 * na,
            "stress": 8 * nr,
            "matched": 8 * min(na, 2 * ns),
            "repeat": 8 * nr,
        },
        "Run counts",
    )
    return (
        groups,
        blocks_out,
        {
            "runs": sum(counts.values()),
            "unique": len(keys),
            "by_stage": dict(counts),
            "paths": paths,
            "unique_paths": unique_paths,
            "max_closure": max_close,
            "max_residual": max_residual,
        },
    )


def analyze(out, boot=10000):
    cfg = json.loads((out / "manifest.json").read_text())
    lock = json.loads((out / "locked.json").read_text())
    groups, blocks, counts = verify(out, cfg, lock)
    ids = [r["design"] for r in lock]
    rng = np.random.default_rng(142019)
    n = cfg["sizes"][5]
    draws = rng.integers(n, size=(boot, n))

    def stage(k, level):
        return {d: groups[k, level, d] for d in ids}

    audit = stage("audit", "audit")
    stress = stage("stress", "audit")
    matched = stage("matched", "screen")
    summary, contrasts, noise, lights, comparison = [], [], [], [], []
    samples = []
    sensitivity = []
    for design in lock:
        d = design["design"]
        g = audit[d]
        ret, ext, win = (array(g, k) for k in ("return", "extinction", "window"))
        for low in (0.66, 0.68, 0.69, 0.70, 0.71, 0.72, 0.73, 0.74, 0.75):
            for ceiling in (0.02, 0.04, 0.06, 0.08, 0.10, 0.15, 0.20, 0.35):
                for width in (0.001, 0.005, 0.0075, 0.010, 0.0125, 0.015, 0.020, 0.025):
                    sensitivity.append(
                        {
                            "design": d,
                            "min_return": low,
                            "max_extinction": ceiling,
                            "max_window": width,
                            "success": int(np.sum((ret >= low) & (ext <= ceiling) & (win <= width))),
                            "n": n,
                            "fail_return": int(np.sum(ret < low)),
                            "fail_extinction": int(np.sum(ext > ceiling)),
                            "fail_window": int(np.sum(win > width)),
                        }
                    )
        s = int(sum(row["violation"] == 0 for row in g))
        lo = lower(s, n, 0.05 / len(ids))
        row = dict(
            **design,
            n=n,
            success=s,
            pass_rate=s / n,
            point_lower=lower(s, n),
            family_lower=lo,
            certified=int(lo >= 0.95),
            strict_success=sum(q["strict_violation"] == 0 for q in g),
            stress_success=sum(q["violation"] == 0 for q in stress[d]),
            stress_n=len(stress[d]),
            stress_score=mean(q["score"] for q in stress[d]),
        )
        for k, b in zip(("return", "extinction", "window"), cfg["limits"], strict=True):
            row["fail_" + k] = sum(q[k] < b if k == "return" else q[k] > b for q in g)
        for k in METRICS:
            y = array(g, k)
            row[k] = float(y.mean())
            row[k + "_se"] = float(y.std(ddof=1) / math.sqrt(n))
            row[k + "_q05"], row[k + "_q95"] = map(float, np.quantile(y, [0.05, 0.95]))
        summary.append(row)
        for st, group in [("audit", g), ("stress", stress[d])]:
            for l in sorted({q["light"] for q in group}):
                v = [q for q in group if q["light"] == l]
                lights.append(
                    dict(
                        design=d,
                        stage=st,
                        light=l,
                        n=len(v),
                        success=sum(q["violation"] == 0 for q in v),
                        **{k: float(array(v, k).mean()) for k in METRICS},
                    )
                )
        samples.append([[q[k] for k in (*OBJECTIVES, "return", "extinction", "window")] for q in g])
    for a, b in combinations(ids, 2):
        for k in (*OBJECTIVES, "score", "index_score", "return", "window", "extinction", "violation"):
            contrasts.append(
                dict(a=a, b=b, metric=k, n=n, **paired(array(audit[a], k), array(audit[b], k), draws))
            )
    for l in REPEATS:
        x, y = [groups["repeat", l, f + "-control"] for f in CONTROLS]
        rn = len(x)
        rd = rng.integers(rn, size=(boot, rn))
        for k in (*OBJECTIVES, "score", "brightness", "extinction"):
            a, b = array(x, k), array(y, k)
            noise.append(
                dict(
                    level=l,
                    metric=k,
                    n=rn,
                    oec=float(a.mean()),
                    oec_sd=float(a.std(ddof=1)),
                    round=float(b.mean()),
                    round_sd=float(b.std(ddof=1)),
                    **paired(a, b, rd),
                )
            )
    m = len(matched[ids[0]])
    for f in (*CONTROLS, "both"):
        names = [d for d in ids if f == "both" or d.startswith(f + "-")]

        def compare(label, x, y, f=f, names=names):
            a, b = int(x.argmax()), int(y.argmax())
            tau = float(kendalltau(x, y).statistic)
            comparison.append(
                {
                    "family": f,
                    "comparison": label,
                    "n": m,
                    "kendall": tau if np.isfinite(tau) else None,
                    "selected": names[a],
                    "reference": names[b],
                    "regret": float(y[b] - y[a]),
                    "relative": float((y[b] - y[a]) / y[b]) if y[b] else None,
                }
            )

        coarse = np.column_stack([array(matched[d], "score") for d in names])
        fine = np.column_stack([array(audit[d][:m], "score") for d in names])
        alt = np.column_stack([array(audit[d][:m], "index_score") for d in names])
        compare("screen vs audit", coarse.mean(0), fine.mean(0))
        compare("index scale vs 113", alt.mean(0), fine.mean(0))
        if m < n:
            compare(
                "coarse vs new scenes",
                coarse.mean(0),
                np.array([array(audit[d][m:], "score").mean() for d in names]),
            )
            comparison[-1].update(n=n - m)
    for label, rows in [
        ("finalists", summary),
        ("paired", contrasts),
        ("repeats", noise),
        ("by-light", lights),
        ("fidelity", comparison),
        ("search", blocks),
    ]:
        save(out / (label + ".csv"), rows)
    save(out / "sensitivity.csv", sensitivity)
    bundle = {
        "config": cfg,
        "counts": counts,
        "finalists": summary,
        "search": blocks,
        "fidelity": comparison,
        "lights": lights,
        "repeats": noise,
        "boot": boot,
        "paired": [r for r in contrasts if r["metric"] == "score"],
        "samples": samples,
    }
    if (out / "confirm" / "effects.csv").exists():
        confirm_dir = out / "confirm"
        protocol = json.loads((confirm_dir / "protocol.json").read_text())
        check(protocol["config"] == cfg and protocol["lock"] == lock, "Inconsistent confirmation")
        bundle["effects"] = list(read(confirm_dir / "effects.csv"))
        bundle["regret"] = list(read(confirm_dir / "regret.csv"))
    text = json.dumps(bundle, separators=(",", ":"), allow_nan=False)
    atomic(out / "summary.json", text)
    from .report import document

    atomic(out / "study.html", document(out / "summary.json"))
    print(counts)
    return bundle


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, required=True)
    analyze(p.parse_args().data)
