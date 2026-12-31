"""Optical arcs, registered positive-tilt frames and multiscale scintillation."""

import json
import math
import os
from statistics import mean
from ..engine import check, digest
from ..design import OBJECTIVES
from ..firelab.protocol import encode
from .protocol import cells, temporal, spatial, plan
from .utility import sensitivity, summarize

RAW = ("observations", "frames", "events", "weights", "films")
TABLES = ("spatial", "temporal", "flashes", "utility", "objectives", *RAW)


def spatial_series(db, t, name, light):
    from ..refine_analysis import rebin

    m = db.manifest
    base = m["widths"][0]
    for width in m["widths"]:
        db.phase = f"Spatial · {name} · {light} · {width}px"
        jobs = [spatial(m, name, light, i, width) for i in range(m["repeats"])]
        for i, (x, c) in enumerate(zip(jobs, db.batch(jobs), strict=True)):
            if width == base:
                if i == 0:
                    target = c["arc"]
                t["observations"].append(
                    dict(
                        name=name,
                        light=light,
                        repeat=i,
                        key=db.key(x),
                        **{k: c["metrics"][k] for k in OBJECTIVES},
                    )
                )
            fixed = target.evaluate(rebin(c["arc"], c["xyz"], width, target, base))[0]
            for detector, metrics in (("native", c["metrics"]), ("fixed", fixed)):
                t["spatial"].append(
                    dict(
                        name=name,
                        light=light,
                        width=width,
                        spp=x["spp"],
                        repeat=i,
                        key=db.key(x),
                        detector=detector,
                        side=width if detector == "native" else base,
                        **{
                            k: metrics[k]
                            for k in ("brightness", "fire", "motion", "extinction")
                        },
                    )
                )


def trajectory(db, t, name, light, repeat):
    import numpy as np

    m = db.manifest
    width = m["temporal_side"]
    labels = []
    angles = m["angles"]
    films = np.full((len(angles), width, width), np.nan, dtype=np.float64)
    db.phase = f"Rock · {name} · {light} · repeat {repeat+1}"
    jobs = [temporal(m, name, light, repeat, a) for a in angles]
    for k in range(0, len(jobs), 16):
        group = jobs[k : k + 16]
        for j, (x, c) in enumerate(zip(group, db.batch(group), strict=True), k):
            frame = c["panes"][2]
            check(
                frame["yaw"] == m["yaw"] and frame["elevation"] == 90 - angles[j],
                "Tilt sequence is misregistered",
            )
            arc = c["arc"]
            ids = arc.panes[2][0]
            films[j].flat[arc.labels[ids, 1]] = np.maximum(0.0, c["xyz"][ids, 1])
            labels.append(arc.facets(2, c["xyz"]))
            t["frames"].append(
                dict(
                    name=name,
                    light=light,
                    repeat=repeat,
                    angle=angles[j],
                    key=db.key(x),
                    seed=x["seed"],
                    wave_seed=x["wavelength-seed"],
                    spp=x["spp"],
                    brightness=frame["brightness"],
                )
            )
    return films, labels


def film_file(db, t, name, light, repeat, luma):
    import numpy as np

    m = db.manifest
    angles = np.array(m["angles"])
    meta = dict(
        source="simulation",
        geometry=m["anchors"][name],
        light=light,
        field_deg=m["field"],
        yaw_deg=m["yaw"],
        diameter_mm=6.5,
        speed_deg_s=m["speed"],
        exposure_s=0.0,
        fwhm_arcmin=m["blur"],
        repeat=repeat,
    )
    path = db.root / "films" / f"{name}_{light}_r{repeat}.npz"
    if db.verify:
        with np.load(path, allow_pickle=False) as z:
            check(
                np.array_equal(luma, z["luma"], equal_nan=True)
                and np.array_equal(angles, z["angles"])
                and str(z["metadata"]) == encode(meta),
                "Altered simulation sequence",
            )
    else:
        path.parent.mkdir(exist_ok=True)
        tmp = path.with_suffix(".part")
        with tmp.open("wb") as f:
            np.savez_compressed(
                f, luma=luma, angles=angles, metadata=np.array(encode(meta))
            )
        os.replace(tmp, path)
    t["films"].append(
        dict(
            name=name,
            light=light,
            repeat=repeat,
            file=path.name,
            sha256=digest(path.read_bytes()),
        )
    )


def motion(a, b):
    import numpy as np
    from ..estimators import change

    # Facet identifiers are physical mesh ids. The largest visible id may vary.
    n = max(len(a[0]), len(b[0]))

    def pad(x):
        return tuple(np.pad(y, (0, n - len(y))) for y in x)

    return change(pad(a), pad(b))


def series(db, t, name, light):
    import numpy as np
    from .flashes import analyze

    m = db.manifest
    sequences = [trajectory(db, t, name, light, i) for i in range(m["repeats"])]
    for i, (luma, labels) in enumerate(sequences):
        film_file(db, t, name, light, i, luma)
        other = sequences[1 - i][1]
        for step in m["steps"]:
            stride = round(step / m["steps"][0])
            angles = m["angles"][::stride]
            movies = luma[::stride]
            seq = labels[::stride]
            adjacent = [motion(a, b) for a, b in zip(seq[:-1], seq[1:], strict=True)]
            matched = [motion(a, b) for a, b in zip(seq, other[::stride], strict=True)]
            common = dict(name=name, light=light, repeat=i, step=step)
            t["temporal"].append(
                dict(
                    **common,
                    frames=len(angles),
                    motion=mean(adjacent),
                    variation=math.fsum(adjacent),
                    stationary=mean(matched),
                    brightness=float(np.mean(np.nanmean(movies, axis=(1, 2)))),
                )
            )
            for threshold in m["thresholds"]:
                metrics, events = analyze(movies, angles, threshold, m["speed"])
                t["flashes"].append(dict(**common, **metrics))
                t["events"].extend(
                    {**common, "threshold": threshold, **v} for v in events
                )


def run(db, t, publish):
    m = db.manifest
    for name, light in cells(m):
        spatial_series(db, t, name, light)
        publish()
        series(db, t, name, light)
        publish()
    objectives = {}
    for name in sorted(m["anchors"]):
        group = [x for x in t["observations"] if x["name"] == name]
        objectives[name] = [mean(v[k] for v in group) for k in OBJECTIVES]
        t["objectives"].append(
            dict(name=name, **dict(zip(OBJECTIVES, objectives[name], strict=True)))
        )
    t["weights"] = sensitivity(objectives, t["flashes"])
    t["utility"] = summarize(t["weights"])

    publish()


def validate(db, t):
    m = db.manifest
    total = plan(m)

    def tag(r):
        return r["name"], r["light"], r["repeat"]

    panel = {(n, l, i) for n, l in cells(m) for i in range(m["repeats"])}
    for k, extra, axes in [
        ("frames", ("angle",), [m["angles"]]),
        ("temporal", ("step",), [m["steps"]]),
        ("flashes", ("step", "threshold"), [m["steps"], m["thresholds"]]),
        ("spatial", ("width", "detector"), [m["widths"], ["fixed", "native"]]),
        ("observations", (), []),
        ("films", (), []),
    ]:
        from itertools import product

        cells_expected = {(*cell, *p) for cell in panel for p in product(*axes)}
        check(
            len(t[k]) == len(cells_expected)
            and {(*tag(x), *(x[a] for a in extra)) for x in t[k]} == cells_expected,
            "Missing or duplicate " + k,
        )
    check(
        len(db.index) == total["arcs"]
        and sum(x["paths"] for x in db.index.values()) == total["paths"],
        "Wrong scintillation budget",
    )
    check(
        {x["key"] for k in ("frames", "spatial") for x in t[k]} == set(db.index),
        "Missing measurement keys",
    )
    check(
        sum(x["events"] for x in t["flashes"]) == len(t["events"]),
        "Missing flash events",
    )
    for x in t["spatial"]:
        check(
            x["width"] ** 2 * x["spp"] == m["widths"][0] ** 2 * m["cell_spp"],
            "Unequal spatial budget",
        )
    for x in t["temporal"]:
        check(
            (x["frames"] - 1) * x["step"] == 16
            and math.isclose(x["variation"], x["motion"] * (x["frames"] - 1)),
            "Incorrect step or motion sum",
        )
    for cell in panel:
        series_rows = [x for x in t["frames"] if tag(x) == cell]
        check(
            len({(x["seed"], x["wave_seed"]) for x in series_rows}) == 1,
            "Unpaired temporal samples",
        )
    check(
        {p.name for p in (db.root / "films").glob("*.npz")}
        == {x["file"] for x in t["films"]},
        "Unexpected film archive",
    )
    check(
        {
            p.relative_to(db.root / "raw").as_posix()
            for p in (db.root / "raw").rglob("*.json.gz")
        }
        == {k[:2] + "/" + k + ".json.gz" for k in db.index},
        "Capture inventory mismatch",
    )
