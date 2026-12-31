"""Verify raw arcs, rebin linear detectors, and compare nested levels by paired seed."""

import argparse
import base64
import csv
import json
import math
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

from .convergence import record_path
from .engine import atomic, check
from .estimators import Arc, change, decode
from .refinement import control_jobs, jobs, protocol, record
from .refinement_view import document
from .run import save
from .trajectory import MARGINS, RESPONSES, integrate, levels

DRAWS = 10000
BOOTSTRAP_SEED = 161607


def subarc(labels, field, width, n):
    """Retain the same three camera poses for every non-angular comparison."""
    k = (n - 1) // 2
    mask = (labels[:, 0] % k) == 0
    support = labels[mask].copy()
    support[:, 0] //= k
    return Arc(support, width), field[mask]


def rebin(arc, field, width, target, side):
    """Integrate subpixels over exactly the reference mask and use its centre facet labels."""
    factor, rem = divmod(width, side)
    check(
        factor >= 1 and not rem and len(arc.panes) == len(target.panes),
        "Noninteger pixel ratio or wrong poses",
    )
    result = np.empty((len(target.labels), 6))
    for (source, _, _), (dest, _, _) in zip(arc.panes, target.panes, strict=True):
        # Lookup by pixel id, never by compressed signal-row position.
        index = np.full(width * width, -1, dtype=np.int64)
        index[arc.labels[source, 1]] = source
        y, x = np.divmod(target.labels[dest, 1], side)
        origin = (y * width + x) * factor
        offsets = (np.arange(factor)[:, None] * width + np.arange(factor)).ravel()
        children = index[origin[:, None] + offsets]
        check((children >= 0).all(), "A coarse detector cell has incomplete fine support")
        result[dest] = field[children].mean(axis=1)
    return result


def measurements(arc, field, native=None):
    """Reconstruct the native per-view scores, then reuse the views for nested grids."""
    _, panes = arc.evaluate(field, native)
    error = 0.0
    if native is not None:
        error = max(abs(x - native[j][key]) for j, pane in enumerate(panes) for key, x in pane.items())
    facets = [arc.facets(j, field) for j in range(len(panes))]

    @lru_cache(None)
    def compare(i, j):
        return change(facets[i], facets[j])

    by_view = {v: integrate(panes, compare, v) for v in levels(len(panes))}
    half = (len(panes) - 1) // 2
    for i, pane in enumerate(panes):
        if i <= half:
            pane["fixed_lag"] = compare(i, i + half)
    return by_view, panes, error


def raster(arc, field, width, j):
    """Packed 8-bit sRGB preview. Only visualization uses the display transform."""
    ids = arc.panes[j][0]
    xyz = field[ids, :3]
    rgb = (
        xyz
        @ np.array(
            [
                [3.2404542, -1.5371385, -0.4985314],
                [-0.969266, 1.8760108, 0.041556],
                [0.0556434, -0.2040259, 1.0572252],
            ]
        ).T
    )
    lum = np.maximum(0, xyz[:, 1])
    rgb = np.clip(rgb / (1 + lum[:, None]), 0, 1)
    rgb = np.where(rgb < 0.0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - 0.055)
    image = np.full((width * width, 3), (13, 30, 37), dtype=np.uint8)
    image[arc.labels[ids, 1]] = np.rint(255 * rgb).astype(np.uint8)
    if j < len(arc.panes) // 2:
        image = image[::-1]
    return base64.b64encode(image.tobytes()).decode("ascii")


def load_group(root, cfg, tasks, table):
    fields = []
    for meta, flags in tasks:
        name = record_path(root, flags).name
        check(name in table, "Missing raw call index")
        row = table[name]
        m, d, txt = record(root, cfg, flags)
        check(all(row[k] == str(v) for k, v in {**meta, **m}.items()), "Index disagrees with raw record")
        labels, xyz = decode(txt)
        if not fields:
            arc = Arc(labels, meta["side"], meta["views"])
        check(np.array_equal(labels, arc.labels), "Masks differ across seeds")
        fields.append((xyz, d["performance"]["rocking"]["panes"]))
    return arc, fields


def reduce_group(root, cfg, tasks, table, target):
    """Process one case and setting at a time, even for a large campaign."""
    meta = tasks[0][0]
    width, spp, n = meta["side"], meta["spp"], meta["views"]
    base = cfg["plan"][0][0]
    arc, fields = load_group(root, cfg, tasks, table)
    small = arc if n == 3 else subarc(arc.labels, fields[0][0], width, n)[0]
    if width == base:
        if target is None:
            target = small
        check(np.array_equal(small.labels, target.labels), "Support changed on shared poses")
    check(target is not None, "Missing base detector")
    identity = {"family": meta["family"], "light": meta["light"], "side": width, "spp": spp}
    samples = []
    panes = []
    worst = 0.0
    pooled = np.mean([q[0] for q in fields], axis=0)
    for i, (field, native) in enumerate([*fields, (pooled, None)]):
        rep = i if native is not None else "pool"
        measured, views, error = measurements(arc, field, native)
        worst = max(worst, error)
        for v, scores in measured.items():
            samples.append({**identity, "views": v, "detector": "native", "rep": rep, **scores})
        for j, view in enumerate(views):
            panes.append(
                {**identity, "views": n, "rep": rep, "tilt": cfg["tilt"] * (2 * j / (n - 1) - 1), **view}
            )
        if width != base:
            sparse = field if n == 3 else subarc(arc.labels, field, width, n)[1]
            detector = rebin(small, sparse, width, target, base)
            fixed = measurements(target, detector)[0][3]
        else:
            fixed = measured[3]
        samples.append({**identity, "views": 3, "detector": "common", "rep": rep, **fixed})
    # Only retain the dense reference arc and centre previews in the compact viewer file.
    dense = n == max(v for _, _, v in cfg["plan"]) and width == base
    preview = {
        **identity,
        "views": n,
        "images": [raster(arc, pooled, width, j) for j in (range(n) if dense else [n // 2])],
    }
    return target, samples, panes, worst, preview


def summarize(values, reference, draws):
    """Difference is tested level minus finite comparator, paired across seed indices."""
    diff = values - reference
    low, high = np.quantile(diff[draws].mean(axis=1), [0.025, 0.975])
    return {
        "delta": float(diff.mean()),
        "low": float(low),
        "high": float(high),
        "mae": float(np.abs(diff).mean()),
        "rms": float(np.sqrt(np.mean(diff * diff))),
        "se": float(diff.std(ddof=1) / math.sqrt(len(diff))),
    }


def group_curves(cfg, samples):
    groups = defaultdict(lambda: defaultdict(dict))
    base = cfg["plan"][0][0]
    for q in samples:
        w, n, v, det = q["side"], q["spp"], q["views"], q["detector"]
        family, light = q["family"], q["light"]
        keys = []
        if v == 3:
            keys.append(("spatial", n, det, w))
            if det == "native":
                keys.append(("spectral", w, det, n))
            if det == "common":
                keys.append(("equal", n * (w // base) ** 2, det, w))
        if det == "native" and w == base:
            keys.append(("angular", n, det, v))
        for axis, fixed, support, x in keys:
            g = groups[family, light, axis, fixed, support][x]
            check(q["rep"] not in g, "Duplicate replicate")
            g[q["rep"]] = q
    output = []
    n = cfg["replicates"]
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = rng.integers(n, size=(DRAWS, n))
    for (family, light, axis, fixed, det), g in sorted(groups.items()):
        if len(g) < 2:
            continue
        xs = sorted(g)
        for x in xs:
            check(set(g[x]) == set(range(n)) | {"pool"}, "Seed panel is incomplete")
        ref = xs[0] if axis == "equal" else xs[-1]
        for k in (*RESPONSES, "adjacent"):
            if k == "adjacent" and axis != "angular":
                continue
            series = {x: np.array([g[x][i][k] for i in range(n)]) for x in xs}
            for j, x in enumerate(xs):
                y = series[x]
                q = g[x]["pool"]
                avg = float(y.mean())
                metrics = summarize(y, series[ref], draws)
                previous = summarize(y, series[xs[j - 1]], draws) if j else None
                margin = MARGINS.get(k)
                inside = (
                    (metrics["low"] >= -margin and metrics["high"] <= margin)
                    if margin is not None and axis != "equal" and x != ref
                    else None
                )
                output.append(
                    {
                        "family": family,
                        "light": light,
                        "axis": axis,
                        "fixed": fixed,
                        "detector": det,
                        "metric": k,
                        "x": x,
                        "reference": ref,
                        "n": n,
                        "side": q["side"],
                        "spp": q["spp"],
                        "views": q["views"],
                        "paths": 2 * q["side"] ** 2 * q["views"] * q["spp"],
                        "mean": avg,
                        "sd": float(y.std(ddof=1)),
                        "pooled": q[k],
                        "gap": avg - q[k],
                        **metrics,
                        "step": previous["delta"] if previous else None,
                        "step_low": previous["low"] if previous else None,
                        "step_high": previous["high"] if previous else None,
                        "margin": margin,
                        "inside": inside,
                    }
                )
    return output


def conditional(a, b, draws):
    """Each independently jittered pair shares the camera and transport variates."""
    check(a.shape == b.shape and a.ndim == 1, "Wavelength pairs disagree")
    squared = (a - b) ** 2 / 2
    intervals = np.sqrt(squared[draws].mean(axis=1))
    lo, hi = np.quantile(intervals, [0.025, 0.975])
    return {"wave_sd": float(np.sqrt(squared.mean())), "wave_low": float(lo), "wave_high": float(hi)}


def attach_controls(curves, samples, controls, cfg):
    base = cfg["plan"][0][0]

    def lookup(rows):
        return {
            (q["family"], q["light"], q["spp"], q["rep"]): q
            for q in rows
            if q["side"] == base and q["views"] == 3 and q["detector"] == "native" and q["rep"] != "pool"
        }

    a, b = lookup(samples), lookup(controls)
    check(a.keys() == b.keys(), "Unpaired wavelength arms")
    n = cfg["replicates"]
    draws = np.random.default_rng(BOOTSTRAP_SEED).integers(n, size=(DRAWS, n))
    for q in curves:
        if q["axis"] != "spectral" or q["side"] != base:
            continue
        keys = [(q["family"], q["light"], q["spp"], i) for i in range(n)]
        arms = [np.array([panel[k][q["metric"]] for k in keys]) for panel in [a, b]]
        q.update(conditional(*arms, draws))


def checked_batches(root, cfg, name, generate):
    with (root / (name + ".csv")).open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    table = {r["raw"]: r for r in rows}
    tasks = defaultdict(list)
    expected = set()
    for meta, flags in generate(cfg):
        name = record_path(root, flags).name
        check(name not in expected, "Duplicate acquisition")
        expected.add(name)
        tasks[tuple(meta[k] for k in ("family", "light", "side", "spp", "views"))].append((meta, flags))
    check(set(table) == expected and len(rows) == len(expected), "Raw index is incomplete or duplicated")
    return rows, table, tasks


def reference_check(path, cfg, targets, samples):
    """Re-score independent, higher-budget archived fields with this study's definitions."""
    from .convergence import protocol as previous_protocol
    from .precision import read_inputs

    previous = json.loads((path / "protocol.json").read_text())
    check(
        previous
        == previous_protocol("reference", previous["master"], previous["binary"], previous["version"])
        and cfg["cases"] == previous["cases"]
        and cfg["plan"][0][0] == previous["width"]
        and cfg["profile"] == "study",
        "Incompatible high-sampling archive",
    )
    panels, counts = read_inputs(path, previous)
    spp = previous["reference_spp"]
    last = max(n for w, n, _ in cfg["plan"] if w == previous["width"])
    controls = previous["reference_count"]
    rng = np.random.default_rng(BOOTSTRAP_SEED + 1)
    rows = []
    for family in previous["cases"]:
        for light in previous["lights"]:
            panel = panels[family + "-" + light]
            arc = targets[family, light]
            check(
                np.array_equal(arc.labels, panel["arc"].labels), "Archived pixel or facet labels changed"
            )
            images = [panel[spp, i, "A"][0] for i in range(controls)]
            deep = [measurements(arc, x)[0][3] for x in images]
            pool = measurements(arc, np.mean(images, axis=0))[0][3]
            primary = [
                q
                for q in samples
                if q["family"] == family
                and q["light"] == light
                and q["detector"] == "native"
                and q["side"] == previous["width"]
                and q["spp"] == last
                and q["views"] == 3
            ]
            current = {q["rep"]: q for q in primary}
            n = cfg["replicates"]
            ix = rng.integers(n, size=(DRAWS, n))
            iy = rng.integers(controls, size=(DRAWS, controls))
            for k in RESPONSES:
                a = np.array([current[i][k] for i in range(n)])
                b = np.array([q[k] for q in deep])
                lo, hi = np.quantile(a[ix].mean(axis=1) - b[iy].mean(axis=1), [0.025, 0.975])
                rows.append(
                    {
                        "family": family,
                        "light": light,
                        "metric": k,
                        "spp": last,
                        "deep_spp": spp,
                        "mean": float(a.mean()),
                        "deep_mean": float(b.mean()),
                        "delta": float(a.mean() - b.mean()),
                        "low": float(lo),
                        "high": float(hi),
                        "pooled": current["pool"][k],
                        "deep_pooled": pool[k],
                    }
                )
    return {"protocol": previous, "counts": counts, "rows": rows, "bootstrap_seed": BOOTSTRAP_SEED + 1}


def analyze(root):
    cfg = json.loads((root / "protocol.json").read_text())
    check(
        cfg == protocol(cfg["profile"], cfg["master"], cfg["binary"], cfg["version"]),
        "Study protocol changed",
    )
    rows, table, tasks = checked_batches(root, cfg, "calls", jobs)
    controls, indices, pairs = checked_batches(root, cfg, "controls", control_jobs)
    check(not set(indices).intersection(table), "Repeated wavelength arm")
    targets = {}
    samples, panes, previews = [], [], []
    worst = 0.0
    for (f, light, _, _, _), batch in tasks.items():
        target, draws, angles, error, preview = reduce_group(
            root, cfg, batch, table, targets.get((f, light))
        )
        targets[f, light] = target
        samples.extend(draws)
        panes.extend(angles)
        previews.append(preview)
        worst = max(worst, error)
    companion = []
    for (f, light, _, _, _), batch in pairs.items():
        _, draws, _, error, _ = reduce_group(root, cfg, batch, indices, targets[f, light])
        worst = max(worst, error)
        companion.extend(row for row in draws if row["detector"] == "native")
    check(worst < 3e-11, "XYZ and native score disagreement")
    curves = group_curves(cfg, samples)
    attach_controls(curves, samples, companion, cfg)
    pooled = [
        q
        for q in panes
        if q["rep"] == "pool"
        and q["side"] == cfg["plan"][0][0]
        and q["views"] == max(v for _, _, v in cfg["plan"])
    ]
    rows += controls
    counts = {
        "control_arcs": len(controls),
        "arcs": len(rows),
        "paths": sum(int(q["paths"]) for q in rows),
        "poses": sum(int(q["views"]) for q in rows),
        "worst": worst,
        "closure": max(float(q["closure"]) for q in rows),
        "residual": max(float(q["residual"]) for q in rows),
    }
    data = {
        "protocol": cfg,
        "counts": counts,
        "curves": curves,
        "panes": pooled,
        "previews": previews,
        "draws": DRAWS,
        "bootstrap_seed": BOOTSTRAP_SEED,
    }
    if (root / "deep").exists():
        data["sensitivity"] = reference_check(root / "deep", cfg, targets, samples)
        save(root / "sensitivity.csv", data["sensitivity"]["rows"])
    encoded = json.dumps(data, allow_nan=False, separators=(",", ":"))
    for name, values in [
        ("curves", curves),
        ("scores", samples),
        ("panes", panes),
        ("wavelength_b", companion),
    ]:
        save(root / (name + ".csv"), values)
    atomic(root / "refinement.json", encoded)
    atomic(root / "refinement.html", document(root / "refinement.json"))
    print("Verified", counts)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    analyze(args.data)
