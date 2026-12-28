"""Verify native XYZ signals and evaluate finite-sample error, nonlinearity and optimizer stability."""

import argparse
import itertools
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np

from .analyze import paired, read, volume
from .convergence import get_record, jobs, protocol, record_path
from .design import CONTROLS, METHODS, OBJECTIVES, SCALES
from .engine import atomic, check
from .estimators import MARGINS, METRICS, Arc, decode, slope, statistics
from .restarts import run as replay_search
from .run import save

DRAWS = 10000
ANALYSIS_SEED = 151507


def ci(v):
    a = np.asarray(v)
    finite = a[np.isfinite(a)]
    if len(finite) < 0.95 * len(a):
        return None, None
    return tuple(float(x) for x in np.quantile(finite, [0.025, 0.975]))


def reference_resamples(arc, imgs, generator):
    # Multinomial counts avoid computing the same resampled XYZ field thousands of times.
    count = len(imgs)
    weights = generator.multinomial(count, [1.0 / count] * count, size=DRAWS)
    unique, inverse = np.unique(weights, axis=0, return_inverse=True)
    means = [arc.evaluate(np.einsum("i,ijk->jk", u / count, imgs))[0] for u in unique]
    return {k: np.array([q[k] for q in means])[inverse.ravel()] for k in METRICS}


def scalar_rows(group, keys):
    return {k: np.array([d[k] for d in group], float) for k in keys}


def read_inputs(root, cfg):
    """Reproduce every keyed draw and compare data with the engine reduction."""
    calls = list(read(root / "calls.csv"))
    panels = defaultdict(dict)
    paths = 0
    worst = 0.0
    for row, (meta, flags) in zip(calls, jobs(cfg), strict=True):
        check(all(row[k] == str(v) for k, v in meta.items()), "Call index mismatch")
        check(row["raw"] == record_path(root, flags).name, "Raw filename mismatch")
        m, d, txt = get_record(root, cfg, flags)
        check(
            all(math.isclose(v, float(row[k]), abs_tol=1e-13, rel_tol=1e-12) for k, v in m.items()),
            "Raw score mismatch",
        )
        labels, xyz = decode(txt)
        g = panels[meta["case"]]
        if "arc" not in g:
            g["arc"] = Arc(labels, cfg["width"])
        check(np.array_equal(labels, g["arc"].labels), "Pixel support changed with spectral sampling")
        entry = (meta["spp"], meta["rep"], meta["arm"])
        check(entry not in g, "Duplicate draw")
        values, panes = g["arc"].evaluate(xyz, d["performance"]["rocking"]["panes"])
        for k in METRICS:
            worst = max(worst, abs(values[k] - m[k]))
        g[entry] = (xyz, values, panes, m)
        paths += m["paths"]
    check(worst < 3e-11, "Native reduction disagrees with XYZ replay")
    check(len({row["raw"] for row in calls}) == len(calls), "Duplicate raw file")
    return panels, {
        "calls": len(calls),
        "paths": paths,
        "worst": worst,
        "closure": max(float(q["closure"]) for q in calls),
    }


def pool_sensitivity(name, arc, images, spp):
    """All subsets of a fixed size. Overlapping subsets are descriptive, never IID samples."""
    sizes = sorted({1, len(images) // 2, len(images)})
    for m in sizes:
        subset = [
            arc.evaluate(np.mean(images[list(ids)], axis=0))[0]
            for ids in itertools.combinations(range(len(images)), m)
        ]
        for k, v in scalar_rows(subset, METRICS).items():
            yield {
                "case": name,
                "metric": k,
                "spp": spp,
                "size": m,
                "pools": len(v),
                "mean": float(v.mean()),
                "minimum": float(v.min()),
                "maximum": float(v.max()),
            }


def spectral(root, deep=None):
    cfg = json.loads((root / "protocol.json").read_text())
    check(
        cfg == protocol(cfg["profile"], cfg["master"], cfg["binary"], cfg["version"]),
        "Spectral protocol mismatch",
    )
    check(cfg["levels"], "Use the reference profile only as a supplementary deep run")
    panels, counts = read_inputs(root, cfg)
    deep_cfg = None
    sensitivity = []
    if deep is not None:
        deep_cfg = json.loads((deep / "protocol.json").read_text())
        check(
            cfg["profile"] == "study"
            and deep_cfg == protocol("reference", cfg["master"], cfg["binary"], cfg["version"]),
            "Independent deep reference protocol mismatch",
        )
        extra, extra_counts = read_inputs(deep, deep_cfg)
        for key in counts:
            counts[key] = (
                counts[key] + extra_counts[key]
                if key in ["calls", "paths"]
                else max(counts[key], extra_counts[key])
            )
    generator = np.random.default_rng(ANALYSIS_SEED)
    curves, slopes, controls, pairs, raw_nulls, panes, differences, reference, linear = (
        [],
        [],
        [],
        [],
        [],
        [],
        [],
        [],
        [],
    )
    n, levels, ref_n = cfg["replicates"], cfg["levels"], cfg["reference_spp"]
    for name, g in panels.items():
        arc = g["arc"]
        baseline = np.stack([g[ref_n, i, "A"][0] for i in range(cfg["reference_count"])])
        sensitivity.extend(pool_sensitivity(name, arc, baseline, ref_n))
        deep_score = {}
        if deep_cfg:
            dn = deep_cfg["reference_spp"]
            check(np.array_equal(extra[name]["arc"].labels, arc.labels), "Deep reference mask changed")
            high = np.stack([extra[name][dn, i, "A"][0] for i in range(deep_cfg["reference_count"])])
            deep_score = arc.evaluate(high.mean(axis=0))[0]
            sensitivity.extend(pool_sensitivity(name, arc, high, dn))
        ref_image = baseline.mean(axis=0)
        ref, _ = arc.evaluate(ref_image)
        ref_boot = reference_resamples(arc, baseline, generator)
        ref_each = [arc.evaluate(x)[0] for x in baseline]
        for k in METRICS:
            low, high = ci(ref_boot[k])
            reference.append(
                {
                    "case": name,
                    "metric": k,
                    "n": len(baseline),
                    "spp": ref_n,
                    "value": ref[k],
                    "deep": deep_score.get(k),
                    "score_mean": float(np.mean([q[k] for q in ref_each])),
                    "seed_sd": float(np.std([q[k] for q in ref_each], ddof=1)),
                    "low": low,
                    "high": high,
                }
            )
        idx = generator.integers(n, size=(DRAWS, n))
        ix = generator.integers(n // 2, size=(DRAWS, n // 2))
        by_level = {}
        for spp in levels:
            a = [g[spp, i, "A"] for i in range(n)]
            b = [g[spp, i, "B"] for i in range(n)]
            for i in range(n):
                for k in ("wlr", "wlr_se", "spread", "window", "return"):
                    check(
                        a[i][3][k] == b[i][3][k] == g[levels[0], i, "A"][3][k],
                        "Non-spectral control changed " + k,
                    )
                for arm, data in [("A", a[i]), ("B", b[i])]:
                    for j, p in enumerate(data[2]):
                        panes.append(dict(case=name, spp=spp, rep=i, arm=arm, tilt=8 * (j - 1), **p))
                self_null = arc.null(a[i][0], a[i][0])
                check(
                    self_null["stationary"] == 0
                    and self_null["null_fire"] == 0
                    and math.isclose(self_null["rocked"], a[i][1]["motion"], abs_tol=1e-13),
                    "Broken identity control",
                )
            avg_field = np.mean([d[0] for d in a], axis=0)
            pooled, _ = arc.evaluate(avg_field)
            y_ref = ref_image[:, 1]
            y = np.stack([d[0][:, 1] for d in a])
            linear.append(
                {
                    "case": name,
                    "spp": spp,
                    "pixels": len(y_ref),
                    "per_pixel_rmse": float(np.sqrt(np.mean((y - y_ref) ** 2))),
                    "pooled_pixel_rmse": float(np.sqrt(np.mean((avg_field[:, 1] - y_ref) ** 2))),
                    "per_pixel_sd": float(np.sqrt(np.mean(y.var(axis=0, ddof=1)))),
                }
            )
            for source in ("identity", "wavelength", "independent"):
                null = []
                for i in range(0, n, 2 if source == "independent" else 1):
                    x = a[i][0]
                    z = x if source == "identity" else b[i][0] if source == "wavelength" else a[i + 1][0]
                    row = arc.null(x, z)
                    null.append(row)
                    raw_nulls.append(
                        dict(
                            case=name,
                            spp=spp,
                            source=source,
                            left_rep=i,
                            right_rep=i + (source == "independent"),
                            **row,
                        )
                    )
                draw = ix if source == "independent" else idx
                for k, v in scalar_rows(null, null[0]).items():
                    low, high = ci(v[draw].mean(1))
                    controls.append(
                        {
                            "case": name,
                            "spp": spp,
                            "source": source,
                            "metric": k,
                            "n": len(v),
                            "mean": float(v.mean()),
                            "low": low,
                            "high": high,
                        }
                    )
            pooled_pairs = [arc.evaluate((a[i][0] + a[i + 1][0]) / 2)[0] for i in range(0, n, 2)]
            values = scalar_rows([v[1] for v in a], METRICS)
            twin = scalar_rows([v[1] for v in b], METRICS)
            by_level[spp] = values
            for k, y in values.items():
                z = twin[k]
                before = y.reshape(-1, 2).mean(axis=1)
                after = np.array([q[k] for q in pooled_pairs])
                gaps = before - after
                for j, v in enumerate(gaps):
                    pairs.append(
                        {
                            "case": name,
                            "spp": spp,
                            "metric": k,
                            "pair": j,
                            "score_average": before[j],
                            "score_of_averaged_XYZ": after[j],
                            "gap": v,
                        }
                    )
                gap_lo, gap_hi = ci(gaps[ix].mean(1))
                # Resample transport seeds, preserving wavelength pairs and across-spp pairing.
                err = y - ref[k]
                bw = y[idx].mean(1) - ref_boot[k]
                low, high = ci(bw)
                lo, hi = ci(np.sqrt(np.mean((y[idx] - ref_boot[k][:, None]) ** 2, axis=1)))
                wlo, whi = ci(np.sqrt(np.mean((y[idx] - z[idx]) ** 2, axis=1) / 2))
                curves.append(
                    dict(
                        case=name,
                        metric=k,
                        spp=spp,
                        n=n,
                        **statistics(y, z),
                        ref=ref[k],
                        error=float(err.mean()),
                        low=low,
                        high=high,
                        mae=float(np.abs(err).mean()),
                        rmse=float(np.sqrt(np.mean(err**2))),
                        rmse_low=lo,
                        rmse_high=hi,
                        wavelength_low=wlo,
                        wavelength_high=whi,
                        pooled=pooled[k],
                        pool_gap=float(y.mean() - pooled[k]),
                        pair_gap=float(gaps.mean()),
                        gap_low=gap_lo,
                        gap_high=gap_hi,
                        margin=MARGINS[k],
                        inside=int(low >= -MARGINS[k] and high <= MARGINS[k]),
                    )
                )
        for k in METRICS:
            z = np.stack([by_level[s][k] for s in levels])
            for i in range(1, len(levels)):
                differences.append(
                    dict(
                        case=name,
                        metric=k,
                        start=levels[i - 1],
                        end=levels[i],
                        n=n,
                        **paired(z[i], z[i - 1], idx),
                    )
                )

            def fit(values, boot, label, k=k, name=name):
                coef = slope(levels, values)
                h = np.log(np.asarray(levels, float))
                h -= h.mean()
                valid = (boot > 0).all(axis=0)
                rates = np.full(DRAWS, np.nan)
                rates[valid] = -(h[:, None] * np.log(boot[:, valid])).sum(0) / (h @ h)
                low, high = ci(rates)
                slopes.append(
                    {
                        "case": name,
                        "metric": k,
                        "scale": label,
                        "exponent": coef,
                        "low": low,
                        "high": high,
                        "valid_draws": int(valid.sum()),
                    }
                )

            fit(z.std(axis=1, ddof=1), z[:, idx].std(axis=2, ddof=1), "sd")
            fit(
                np.mean((z - ref[k]) ** 2, axis=1) ** 0.5,
                np.mean((z[:, idx] - ref_boot[k][None, :, None]) ** 2, axis=2) ** 0.5,
                "rmse",
            )
    for label, rows in [
        ("curves", curves),
        ("rates", slopes),
        ("controls", controls),
        ("null_pairs", raw_nulls),
        ("pool_pairs", pairs),
        ("panes", panes),
        ("increments", differences),
        ("reference", reference),
        ("linear", linear),
        ("pool_sizes", sensitivity),
    ]:
        save(root / (label + ".csv"), rows)
    return {
        "protocol": cfg,
        "deep": deep_cfg,
        "pools": sensitivity,
        "counts": counts,
        "curves": curves,
        "rates": slopes,
        "controls": controls,
        "reference": reference,
        "linear": linear,
        "increments": differences,
    }


def restart_summary(root, workers):
    cfg = json.loads((root / "protocol.json").read_text())
    # Verify every proposal, score, ranking, lock and test panel independently of the study CSV files.
    replay_search(root, cfg["profile"], cfg["master"], None, workers, True)
    blocks, pop, gens, _ns, nt = cfg["budget"]
    calls = list(read(root / "calls.csv"))
    distinct = {r["key"]: r for r in calls}
    panels = defaultdict(list)
    for q in read(root / "proposals.csv"):
        panels[q["family"], q["method"], int(q["block"])].append(q)
    finals = {(q["design"], q["level"]): q for q in read(root / "finals.csv")}
    pairs = defaultdict(dict)
    for q in calls:
        if q["level"] != "train":
            pairs[q["design"], int(q["i"])][q["level"]] = q
    records = []
    effects = []
    for (family, method, b), archive in panels.items():
        chosen = [q for q in archive if q["chosen"] == "1"]
        check(len(archive) == pop * gens and len(chosen) == 1, "Missing winner")
        d = chosen[0]["design"]
        lo = finals[d, "low"]
        hi = finals[d, "high"]
        front = [q for q in archive if int(q["rank"]) == 0 and not int(q["failures"])]
        hv = volume(
            [
                tuple(float(q[k]) / (float(q[k]) + s) for k, s in zip(OBJECTIVES, SCALES, strict=True))
                for q in front
            ]
        )
        held = [pairs[d, i] for i in range(nt)]
        for r in held:
            check(
                all(
                    r["low"][k] == r["high"][k]
                    for k in (
                        "seed",
                        "light",
                        "yaw",
                        "observer",
                        "rotation",
                        "wlr",
                        "spread",
                        "return",
                        "window",
                    )
                ),
                "Non-spectral difference in restart test",
            )
        records.append(
            dict(
                family=family,
                method=method,
                block=b,
                design=d,
                feasible=sum(int(v["failures"]) == 0 for v in archive),
                front=len(front),
                volume=hv,
                train=float(hi["train_score"]),
                low=float(lo["score"]),
                score=float(hi["score"]),
                low_minus_high=float(lo["score"]) - float(hi["score"]),
                passes=nt - int(hi["failures"]),
                low_passes=nt - int(lo["failures"]),
                strict=sum(float(v["high"]["strict"]) == 0 for v in held),
                **{k: float(hi[k]) for k in OBJECTIVES},
            )
        )
    generator = np.random.default_rng(ANALYSIS_SEED + 1)
    draws = generator.integers(blocks, size=(DRAWS, blocks))
    summaries = []
    metrics = ("volume", "score", "low", "low_minus_high", "passes", "strict", *OBJECTIVES)
    decisions = []
    for f in CONTROLS:
        m = {}
        for method in METHODS:
            rows = sorted(
                [r for r in records if r["family"] == f and r["method"] == method],
                key=lambda r: r["block"],
            )
            check([r["block"] for r in rows] == list(range(blocks)), "Incomplete replication")
            m[method] = scalar_rows(rows, metrics)
            values = m[method]["score"]
            bounds = ci(values[draws].mean(1))
            summaries.append(
                dict(
                    family=f,
                    method=method,
                    n=blocks,
                    score_sd=float(values.std(ddof=1)),
                    ci_low=bounds[0],
                    ci_high=bounds[1],
                    **{k: float(v.mean()) for k, v in m[method].items()},
                )
            )
        for a, b in [("nsga2", "random"), ("nsga2", "grid"), ("random", "grid")]:
            for k in metrics:
                x, y = m[a][k], m[b][k]
                effects.append(
                    dict(
                        family=f,
                        a=a,
                        b=b,
                        metric=k,
                        n=blocks,
                        wins=int((x > y).sum()),
                        ties=int((x == y).sum()),
                        **paired(x, y, draws),
                    )
                )
        for b in range(blocks):
            low, high = [
                max(METHODS, key=lambda method: m[method][level][b]) for level in ("low", "score")
            ]
            decisions.append(
                {
                    "family": f,
                    "block": b,
                    "low": low,
                    "high": high,
                    "loss": float(m[high]["score"][b] - m[low]["score"][b]),
                }
            )
    for name, rows in [
        ("blocks", records),
        ("methods", summaries),
        ("paired", effects),
        ("decisions", decisions),
    ]:
        save(root / (name + ".csv"), rows)
    return {
        "protocol": cfg,
        "counts": {
            "proposals": blocks * 6 * pop * gens,
            "logical": len(calls),
            "distinct": len(distinct),
            "paths": sum(int(q["paths"]) for q in distinct.values()),
            "closure": max(float(r["closure"]) for r in calls),
        },
        "blocks": records,
        "methods": summaries,
        "paired": effects,
        "decisions": decisions,
    }


def analyze(data, workers=4):
    from .dashboard import document

    spec = spectral(data / "spectral", data / "deep" if (data / "deep").exists() else None)
    restart = restart_summary(data / "restarts", workers)
    check(spec["protocol"]["binary"] == restart["protocol"]["binary"], "Different executables")
    check(spec["protocol"]["profile"] == restart["protocol"]["profile"], "Profile mismatch")
    check(spec["protocol"]["version"] == restart["protocol"]["version"], "Version mismatch")
    bundle = {
        "version": spec["protocol"]["version"],
        "draws": DRAWS,
        "seed": ANALYSIS_SEED,
        "spectral": spec,
        "optimizers": restart,
    }
    atomic(data / "precision.json", json.dumps(bundle, allow_nan=False, separators=(",", ":")))
    atomic(data / "convergence.html", document(data / "precision.json"))
    print("Verified spectra:", spec["counts"])
    print("Verified searches:", restart["counts"])
    return bundle


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    opt = parser.parse_args()
    analyze(opt.data, opt.jobs)
