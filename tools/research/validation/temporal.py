"""Two-phase rocking at paired spectral budgets and fixed exposure time.

The viewer and plan must import without NumPy. Only the worker loads arrays.
"""

import json
import math
import os
from collections import defaultdict
from itertools import product
from pathlib import Path
from statistics import mean

from ..engine import check, digest
from ..firelab.protocol import encode
from ..robustness.protocol import flags
from ..scintillation.study import motion

RAW = ("temporal_samples", "temporal_frames", "films")
TABLES = ("temporal", *RAW)


def settings(profile):
    side, fine, budgets, cuts, lights = {
        "smoke": (12, 2.0, [8, 16], 2, 1),
        "pilot": (24, 0.25, [16, 32], 3, 1),
        "work": (40, 0.03125, [16, 64], 4, 2),
    }[profile]
    steps = [fine]
    while steps[-1] < 8:
        steps.append(2 * steps[-1])
    return dict(
        names=["oec-p008", "oec-5375", "oec-n2", "round-40"][:cuts],
        lights=["studio", "stripboxes"][:lights],
        budgets=budgets,
        side=side,
        speed=8.0,
        yaw=25.0,
        threshold=2.0,
        exposures=[0.0, 1 / 256],
        repeats=2,
        phases=[0.0, 0.5],
        steps=steps,
        angles=[0.125 + k * fine for k in range(1 + int(16 / fine))],
    )


def centers(cfg, step, phase):
    """Shift the sampling origin by half a frame while keeping 16° of motion."""
    start = cfg["angles"][0] + phase * step
    return [start + k * step for k in range(1 + round(16 / step))]


def _support(angles, delta):
    """Nearest fine neighbours. Hold the endpoints of each sweep constant."""
    return (
        [max(a - delta, angles[0]) for a in angles],
        [min(a + delta, angles[-1]) for a in angles],
    )


def lattice(cfg):
    # Powers of two make every requested centre an exact binary fraction.
    angles = set()
    for step, phase in product(cfg["steps"], cfg["phases"]):
        seq = centers(cfg, step, phase)
        angles.update(seq)
        for extra in _support(seq, cfg["steps"][0]):
            angles.update(extra)
    return sorted(angles)


def cells(cfg):
    return product(cfg["names"], cfg["lights"], cfg["budgets"])


def plan(m):
    cfg = m["temporal"]
    count = len(lattice(cfg)) * cfg["repeats"] * len(cfg["names"]) * len(cfg["lights"])
    return [
        dict(
            stage=f"Temporal · {spp} spp",
            arcs=count,
            paths=count * 6 * cfg["side"] ** 2 * spp,
        )
        for spp in cfg["budgets"]
    ]


def request(m, name, light, spp, repeat, angle):
    cfg = m["temporal"]
    # Share path and wavelength seeds within a lighting/replicate cell across
    # poses, cuts and budgets. The two replicates use separate streams.
    return flags(
        m,
        name,
        light,
        cfg["side"],
        spp,
        "validation-27-temporal",
        repeat,
        g=m["anchors"][name],
        tilt=angle,
        yaw=cfg["yaw"],
    )


def _capture(db, t, name, light, spp, repeat, angles):
    import numpy as np

    m = db.manifest
    cfg = m["temporal"]
    side = cfg["side"]
    y = np.full((len(angles), side, side), np.nan)
    facets = []
    db.phase = f"Temporal · {name} · {light} · {spp} spp · repeat {repeat + 1}"
    # Reduce immediately instead of retaining a full sequence of optical arcs.
    for start in range(0, len(angles), 24):
        jobs = [
            request(m, name, light, spp, repeat, a) for a in angles[start : start + 24]
        ]
        for j, (x, c) in enumerate(zip(jobs, db.batch(jobs), strict=True), start):
            frame = c["panes"][2]
            check(
                frame["yaw"] == cfg["yaw"] and frame["elevation"] == 90 - angles[j],
                "Temporal camera pose mismatch",
            )
            arc = c["arc"]
            ids = arc.panes[2][0]
            y[j].flat[arc.labels[ids, 1]] = np.maximum(0.0, c["xyz"][ids, 1])
            facets.append(arc.facets(2, c["xyz"]))
            t["temporal_frames"].append(
                dict(
                    name=name,
                    light=light,
                    spp=spp,
                    repeat=repeat,
                    angle=angles[j],
                    key=db.key(x),
                    seed=x["seed"],
                    wave_seed=x["wavelength-seed"],
                    brightness=frame["brightness"],
                )
            )
    return y, facets


def load_film(root, row):
    """Verify the saved phase-zero physical comparison reference before use."""
    import numpy as np

    filename = row["file"]
    check(Path(filename).name == filename, "Invalid temporal film path")
    path = Path(root) / "films" / filename
    check(digest(path.read_bytes()) == row["sha256"], "Temporal film checksum mismatch")
    with np.load(path, allow_pickle=False) as z:
        return z["luma"], z["angles"], json.loads(z["metadata"].item())


def _store_film(db, t, name, light, spp, repeat, luma):
    import numpy as np

    m, cfg = db.manifest, db.manifest["temporal"]
    meta = dict(
        source="simulation",
        geometry=list(m["anchors"][name]),
        light=light,
        field_deg=m["field"],
        yaw_deg=cfg["yaw"],
        diameter_mm=6.5,
        speed_deg_s=cfg["speed"],
        exposure_s=0.0,
        fwhm_arcmin=m["blur"],
        repeat=repeat,
        spp=spp,
    )
    path = db.root / "films" / f"{name}_{light}_s{spp}_r{repeat}.npz"
    if db.verify:
        with np.load(path, allow_pickle=False) as z:
            check(
                np.array_equal(luma, z["luma"], equal_nan=True)
                and np.array_equal(cfg["angles"], z["angles"])
                and str(z["metadata"]) == encode(meta),
                "Temporal film differs on replay",
            )
    else:
        path.parent.mkdir(exist_ok=True)
        temp = path.with_suffix(".part")
        with temp.open("wb") as fp:
            np.savez_compressed(
                fp,
                luma=luma,
                angles=np.array(cfg["angles"]),
                metadata=np.array(encode(meta)),
            )
        os.replace(temp, path)
    t["films"].append(
        dict(
            name=name,
            light=light,
            spp=spp,
            repeat=repeat,
            file=path.name,
            sha256=digest(path.read_bytes()),
        )
    )


def expose(y, index, angles, delta, width):
    """Box integration with fixed fine knots, then subsampling to frame centres."""
    check(0 <= width <= delta, "Shutter exceeds the fine time step")
    out = y[[index[a] for a in angles]].copy()
    if width:
        # Each half of the shutter integrates a linear segment between the
        # centre and its fine neighbour. NaN masks incomplete spatial support.
        center = out.copy()
        for neighbours in _support(angles, delta):
            out += (y[[index[a] for a in neighbours]] - center) * (width / (8 * delta))
    return out


def controls(seq, other):
    """Compare adjacent and stationary facet changes under the same coupling."""
    check(len(seq) == len(other) >= 2, "Mismatched paired trajectory")
    paired = [motion(a, b) for a, b in zip(seq[:-1], seq[1:], strict=True)]
    independent = [motion(a, b) for a, b in zip(seq[:-1], other[1:], strict=True)]
    return dict(
        motion=mean(paired),
        variation=math.fsum(paired),
        shared_stationary=mean(motion(a, a) for a in seq[:-1]),
        independent_motion=mean(independent),
        stationary=mean(
            motion(a, b) for a, b in zip(seq[:-1], other[:-1], strict=True)
        ),
    )


def _summarize(samples):
    def average(key):
        values = [r[key] for r in samples if r[key] is not None]
        return mean(values) if values else None

    phases = sorted({r["phase"] for r in samples})
    repeats = sorted({r["repeat"] for r in samples})
    by_phase = [mean(r["rate_hz"] for r in samples if r["phase"] == p) for p in phases]
    by_repeat = [
        mean(r["rate_hz"] for r in samples if r["repeat"] == j) for j in repeats
    ]
    return dict(
        frames=samples[0]["frames"],
        phases=len(phases),
        repeats=len(repeats),
        phase_span_hz=max(by_phase) - min(by_phase),
        repeat_span_hz=max(by_repeat) - min(by_repeat),
        complete=sum(r["complete"] for r in samples),
        events=sum(r["events"] for r in samples),
        duration_series=sum(r["duration_s"] is not None for r in samples),
        **{
            k: average(k)
            for k in (
                "rate_hz",
                "duration_s",
                "area",
                "intensity",
                "contrast",
                "motion",
                "stationary",
                "shared_stationary",
                "independent_motion",
                "variation",
                "short_fraction",
            )
        },
    )


def _measure(cfg, t, name, light, spp, angles, captures):
    from ..scintillation.flashes import analyze

    index = {v: i for i, v in enumerate(angles)}
    for step in cfg["steps"]:
        grouped = defaultdict(list)
        for phase in cfg["phases"]:
            seq = centers(cfg, step, phase)
            facets = [[f[index[a]] for a in seq] for _, f in captures]
            for i, (y, _) in enumerate(captures):
                control = controls(facets[i], facets[1 - i])
                for seconds in cfg["exposures"]:
                    movie = expose(
                        y, index, seq, cfg["steps"][0], seconds * cfg["speed"]
                    )
                    stats, tracks = analyze(movie, seq, cfg["threshold"], cfg["speed"])
                    short = sum(
                        not r["left_censored"]
                        and not r["right_censored"]
                        and r["duration"] <= 2 * step
                        for r in tracks
                    )
                    row = dict(
                        name=name,
                        light=light,
                        spp=spp,
                        step=step,
                        exposure_s=seconds,
                        phase=phase,
                        start=seq[0],
                        end=seq[-1],
                        frames=len(seq),
                        repeat=i,
                        short_fraction=(
                            short / stats["complete"] if stats["complete"] else None
                        ),
                        **control,
                        **stats,
                    )
                    grouped[seconds].append(row)
                    t["temporal_samples"].append(row)
        for seconds, rows in grouped.items():
            t["temporal"].append(
                dict(
                    name=name,
                    light=light,
                    spp=spp,
                    step=step,
                    exposure_s=seconds,
                    **_summarize(rows),
                )
            )


def run(db, t, publish):
    m = db.manifest
    cfg = m["temporal"]
    angles = lattice(cfg)
    lookup = {a: i for i, a in enumerate(angles)}
    primary = [lookup[a] for a in cfg["angles"]]
    for name, light, spp in cells(cfg):
        captures = []
        for repeat in range(cfg["repeats"]):
            y, facets = _capture(db, t, name, light, spp, repeat, angles)
            _store_film(db, t, name, light, spp, repeat, y[primary])
            captures.append((y, facets))
        _measure(cfg, t, name, light, spp, angles, captures)
        publish()
    check(
        {p.name for p in (db.root / "films").glob("*.npz")}
        == {x["file"] for x in t["films"]},
        "Unexpected film archive",
    )


def validate(m, t):
    cfg = m["temporal"]
    streams = defaultdict(set)
    grouped = defaultdict(list)
    names = ("name", "light", "spp")
    tags = list(cells(cfg))

    def index(key, axes):
        columns = (*names, *axes)
        found = {tuple(r[k] for k in columns) for r in t[key]}
        expected = {(*cell, *v) for cell in tags for v in product(*axes.values())}
        check(len(t[key]) == len(expected) and found == expected, "Unexpected " + key)

    repeats = range(cfg["repeats"])
    index("films", dict(repeat=repeats))
    index("temporal_frames", dict(repeat=repeats, angle=lattice(cfg)))
    common = dict(step=cfg["steps"], exposure_s=cfg["exposures"])
    index("temporal_samples", dict(**common, phase=cfg["phases"], repeat=repeats))
    index("temporal", common)
    check(
        len({r["key"] for r in t["temporal_frames"]}) == len(t["temporal_frames"]),
        "Repeated temporal capture",
    )
    for r in t["temporal_frames"]:
        streams[r["light"], r["repeat"]].add((r["seed"], r["wave_seed"]))
    check(
        all(len(v) == 1 for v in streams.values())
        and len({next(iter(v)) for v in streams.values()}) == len(streams),
        "Incorrect temporal pairing",
    )
    for r in t["temporal_samples"]:
        check(
            r["frames"] == 1 + round(16 / r["step"])
            and r["start"] == cfg["angles"][0] + r["phase"] * r["step"]
            and r["end"] - r["start"] == 16
            and r["shared_stationary"] == 0
            and math.isclose(r["variation"], (r["frames"] - 1) * r["motion"])
            and r["rate_hz"] == r["onsets"] * cfg["speed"] / 16
            and 0 <= r["complete"] <= r["events"]
            and (r["complete"] == 0) == (r["duration_s"] is None),
            "Inconsistent temporal sample",
        )
        grouped[tuple(r[k] for k in (*names, *common))].append(r)
    for r in t["temporal"]:
        expected = _summarize(grouped[tuple(r[k] for k in (*names, *common))])
        check(all(r[k] == v for k, v in expected.items()), "Temporal summary mismatch")
