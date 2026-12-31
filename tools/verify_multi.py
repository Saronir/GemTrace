#!/usr/bin/env python3
"""Independent numeric and artifact checks for the CPU experiment."""

import argparse
import csv
import json
import math
import statistics as st
import struct
from pathlib import Path
from xml.etree import ElementTree

import viewer

if not __debug__:
    raise RuntimeError("Use regular Python with assertions enabled")
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument("root", type=Path)
cli.add_argument(
    "--partial", action="store_true", help="Check available results while a study is running"
)
args = cli.parse_args()
root, partial = args.root, args.partial


def close(x, y):
    assert abs(x - y) < 1e-10, (x, y)


def read(k):
    j = json.loads((root / (k + ".json")).read_text())
    assert j["version"] == "0.30.0"
    return j


def passes(m, old=False):
    return (
        m["return"] >= (0.75 if old else 0.70)
        and m["extinction"] <= (0.02 if old else 0.08)
        and m["worst_window"] <= 0.01
    )


def aggregate(m, n):
    r = m["rocking"]
    p = r["panes"]
    assert len(p) == n * 6 and r["axes"] == 2 and r["transitions"] == (n - 1) * 6
    for i, x in enumerate(p):
        assert (x["axis"], x["frame"], x["light"]) == (
            i // (n * 3),
            (i // 3) % n,
            ("studio", "soft-window", "stripboxes")[i % 3],
        )
        assert ("motion" in x) == bool(x["frame"])
        close(x["tilt"], -8 + 16 * x["frame"] / (n - 1))
        if x["frame"]:
            assert x["matched_facets"] > 0
    for k in ["fire", "return", "brightness", "extinction", "scintillation"]:
        close(m[k], st.mean(x[k] for x in p))
    for k in ["fire", "return", "brightness"]:
        close(r["min_" + k], min(x[k] for x in p))
    close(r["max_extinction"], max(x["extinction"] for x in p))
    close(m["worst_window"], max(x["window"] for x in [*p, *m["tilt_sweep"]]))
    for k in ["motion", "colour_change", "flash_area"]:
        close(r[k], st.mean(x[k] for x in p if k in x))
    close(sum(m[k] for k in ["return", "leakage", "glare", "absorbed", "residual"]), 1)
    assert m["depth_terminated"] == 0
    close(r["min_motion"], min(x["motion"] for x in p if "motion" in x))
    if "optics" in m:
        o = m["optics"]
        assert o["spread_model"] == "figure" and o["scale"] == 113
        close(o["index_forward"], st.mean(x["index_forward"] for x in o["views"]))
        assert len(o["views"]) == n * 2 and o["threshold_mm"] == 6.4
        assert 0 < o["wlr"] < 1 and 0 <= o["wlr_se"] < 0.02
        for i, v in enumerate(o["views"]):
            close(v["tilt"], p[3 * i]["tilt"])
            assert 0 < v["hits"] <= o["width"] ** 2
            assert 0 <= v["index_forward"] <= v["forward"]
            assert 0 <= v["forward"] <= 1 - v["unpaired"] - v["leakage"] + 1e-12
        close(o["forward"], st.mean(x["forward"] for x in o["views"]))
        close(o["min_forward"], min(x["forward"] for x in o["views"]))


def components(m):
    o, r = m["optics"], m["rocking"]
    return (
        o["wlr"],
        0.75 * o["forward"] + 0.25 * o["min_forward"],
        0.75 * m["fire"] + 0.25 * r["min_fire"],
        0.75 * r["motion"] + 0.25 * r["min_motion"],
    )


def score(m, exclude_spread=False, index_only=False):
    terms = list(components(m))
    if index_only:
        o = m["optics"]
        terms[1] = 0.75 * o["index_forward"] + 0.25 * min(x["index_forward"] for x in o["views"])
    return st.mean(
        v / (v + k)
        for idx, (v, k) in enumerate(zip(terms, (0.25, 0.15, 0.01, 0.1)))
        if not (exclude_spread and idx == 1)
    )


def dominates(x, y):
    return all(a >= b for a, b in zip(x, y)) and any(a > b for a, b in zip(x, y))


def image(k, w):
    data = (root / (k + ".png")).read_bytes()
    assert (
        data[:8] == b"\x89PNG\r\n\x1a\n"
        and struct.unpack(">II", data[16:24]) == (w, w)
        and data[-8:-4] == b"IEND"
    )


def faces(name, stone):
    svg = ElementTree.parse(root / (name + ".svg")).getroot()
    assert svg.findall(".//{http://www.w3.org/2000/svg}polygon")
    mesh = (root / (name + ".obj")).read_text()
    assert sum(line.startswith("v ") for line in mesh.splitlines()) == stone["geometry"]["vertices"]
    with (root / (name + "-facets.csv")).open() as f:
        planes = list(csv.DictReader(f))
    assert len(planes) == stone["geometry"]["facets"]
    for face in planes:
        xyz = list(map(float, face["vertices_mm_x_y_z"].split()))
        normal = [float(face["n" + a]) for a in "xyz"]
        close(math.hypot(*normal), 1)
        for i in range(0, len(xyz), 3):
            close(sum(normal[j] * xyz[i + j] for j in range(3)), float(face["offset_mm"]))


def save(name, records):
    with (root / (name + ".csv")).open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(dict.fromkeys(k for r in records for k in r)))
        writer.writeheader()
        writer.writerows(records)


grid = ["oec", "round", "oec-local", "round-local"]
total = 0
seen = {}
allcases = []
perlight = []
combined = []
results = []
for key in grid:
    opt = read(key)["optimization"]
    cs = opt["candidates"]
    winner = cs[opt["winner_id"]]
    assert len(
        set(tuple(c[k] for k in ("table", "crown", "pavilion", "culet", "lower_half")) for c in cs)
    ) == len(cs)
    assert sum(passes(c["metrics"]) for c in cs) == opt["grid_feasible"]
    assert opt["objective"] == "multi" and opt["risk"] == 0.25 and opt["limit_scope"] == "mean"
    assert {k: v for k, v in opt["weights"].items() if v} == dict(
        wlr=25, dispersion=25, fire=25, motion=25
    )
    local = key.endswith("-local")
    assert len(cs) == (27 if local else 243)
    assert opt["wlr_samples"] == (65536 if local else 16384) and opt["dispersion_width"] == (
        96 if local else 64
    )
    work = [c[tag]["optics"] for c in cs for tag in ("metrics", "confirmation") if tag in c]
    assert sum(o["samples"] for o in work) == opt["wlr_paths"]
    assert sum(o["width"] ** 2 * len(o["views"]) for o in work) == opt["optical_pixels"]
    for tag, flag in [("metrics", "pareto"), ("confirmation", "confirmed_pareto")]:
        vs = {c["id"]: components(c[tag]) for c in cs if c["eligible"] and tag in c}
        for c in cs:
            v = vs.get(c["id"])
            expected = v is not None and not any(dominates(other, v) for other in vs.values())
            assert bool(c.get(flag)) == expected, (key, tag, c["id"], expected)
    assert winner["confirmed_pareto"]
    assert opt["depth_terminated"] == 0 and opt["paths"] == sum(
        c[stage]["paths"] for c in cs for stage in ["metrics", "confirmation"] if stage in c
    )
    total += opt["paths"]
    for c in cs:
        assert c["eligible"] == all(passes(c[k]) for k in ("metrics", "confirmation") if k in c)
        for tag, field in [("metrics", "score"), ("confirmation", "confirmed_score")]:
            if tag not in c:
                continue
            m = c[tag]
            aggregate(m, 3)
            o = m["optics"]
            recheck = tag == "confirmation"
            assert o["samples"] == opt["wlr_samples"] * (4 if recheck else 1)
            assert o["width"] == opt["dispersion_width"] * (2 if recheck else 1)
            assert o["seed"] == (104 if local else 42) + recheck
            close(c[field], score(m))
    assert (
        winner["id"]
        == max(
            (c for c in cs if c["eligible"] and "confirmation" in c), key=lambda c: c["confirmed_score"]
        )["id"]
    )
    print(
        key, len(cs), opt["grid_feasible"], winner["id"], winner["grid_rank"], "eligible", opt["feasible"]
    )
    viewer.write_candidates(root / (key + "-candidates.csv"), opt)
    seen[key] = winner
    if partial and not (root / (key + "-tolerance.json")).exists():
        continue
    t = read(key + "-tolerance")
    a = t["tolerance"]
    aggregate(t["performance"], 3)
    valid = [x for x in a["cases"] if "invalid" not in x]
    assert len(a["cases"]) == 12 and valid
    for x in a["cases"]:
        if "invalid" in x:
            assert x["parameter"] == "culet" and seen[key]["culet"] + x["delta"] < 0
    assert a["depth_terminated"] == 0 and a["extra_paths"] == sum(x["paths"] for x in valid)
    total += a["extra_paths"] + t["performance"]["paths"]
    for x in a["cases"]:
        allcases.append(dict(stone=key, **x, passes=None if "invalid" in x else passes(x)))
    print(
        "perturb",
        key,
        sum(passes(x) for x in valid),
        "of",
        len(valid),
        min(x["return"] for x in valid),
        max(x["worst_window"] for x in valid),
    )
    faces(key + "-tolerance", t)
    b = read(key + "-maps")["maps"]
    close(sum(b["aset"].values()), 1)
    for img in ["aset", "window", "pride", "return"]:
        image(key + "-maps-" + img, 320)
for suffix, names in [("-final", grid + ["classic", "previous", "reference"]), ("-repeat", grid)]:
    for key in names:
        name = key + suffix
        if partial and not (root / (name + ".json")).exists():
            continue
        j = read(name)
        m = j["performance"]
        r = m["rocking"]
        aggregate(m, 7)
        faces(name, j)
        assert (
            j["render"]["seed"] == (271 if suffix == "-final" else 991)
            and j["render"]["observer_deg"] == 15
            and j["render"]["observer_opacity"] == 0.75
        )
        assert m["paths"] == 103219200 and j["compute"]["backend"] == "cpu"
        o = m["optics"]
        assert o["seed"] == j["render"]["seed"] and o["width"] == 256 and o["samples"] == 524288
        results.append(
            dict(
                stone=name,
                score=score(m),
                without_spread=score(m, True),
                index_score=score(m, index_only=True),
                index_forward=o["index_forward"],
                wlr=o["wlr"],
                se=o["wlr_se"],
                forward=o["forward"],
                min_forward=o["min_forward"],
                fire=m["fire"],
                motion=r["motion"],
                light_return=m["return"],
                extinction=m["extinction"],
                window=m["worst_window"],
                eligible=passes(m),
            )
        )
        if key in seen:
            for k, v in zip(
                ["table", "crown", "pavilion", "culet", "lower_half"],
                [
                    "table_ratio",
                    "crown_angle_deg",
                    "pavilion_angle_deg",
                    "culet_ratio",
                    "lower_half_ratio",
                ],
            ):
                close(seen[key][k], j["cut_parameters"][v])
        total += m["paths"]
        print(
            name,
            "fire,return,Y,ext,window,motion,flash,min_ret,max_ext",
            *(
                round(y, 7)
                for y in [
                    m["fire"],
                    m["return"],
                    m["brightness"],
                    m["extinction"],
                    m["worst_window"],
                    r["motion"],
                    r["flash_area"],
                    r["min_return"],
                    r["max_extinction"],
                ]
            ),
            passes(m),
            "dark count",
            sum(x["extinction"] > 0.08 for x in r["panes"]),
        )
        for i, p in enumerate(r["panes"]):
            combined.append(dict(stone=name, index=i, **p, forward=o["views"][i // 3]["forward"]))
            for extra in ["", "-change"]:
                image(name + "-pane-" + str(i) + extra, 80)
        for light in ("studio", "soft-window", "stripboxes"):
            row = dict(stone=name, light=light)
            for k in (
                "fire",
                "brightness",
                "motion",
                "colour_change",
                "flash_area",
                "return",
                "extinction",
            ):
                row[k] = st.mean(p[k] for p in r["panes"] if p["light"] == light and k in p)
            perlight.append(row)
if not partial:
    assert len(results) == 11 and len(combined) == 462 and len(allcases) == 48
    save("four-objectives", results)
    save("tolerance", allcases)
    save("by-light", perlight)
    save("panes", combined)
    print("complete", total, "spectral paths", len(combined), "panes", len(allcases), "perturbations")
