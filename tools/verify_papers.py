#!/usr/bin/env python3
"""Audit the output of reproduce.py. Disagreement with a paper is data."""
import argparse
import csv
import json
import math
from pathlib import Path
import statistics
import struct
import zlib

from reproduce import ASET, WLR, check, summary, write_csv


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def compare(row, **expected):
    for name, value in expected.items():
        actual = row[name]
        same = (actual == value if isinstance(value, str) else
                math.isclose(float(actual), value, abs_tol=1e-11, rel_tol=1e-11))
        require(same, f"Mismatch for {name} in {row}, expected {value}")


def validate_png(path, width):
    raw = path.read_bytes()
    require(raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[-8:-4] == b"IEND" and
            struct.unpack(">II", raw[16:24]) == (width, width), path)
    i = 8
    while i < len(raw):
        length = int.from_bytes(raw[i:i+4], "big")
        j = i+8+length
        require(zlib.crc32(raw[i+4:j]) == int.from_bytes(raw[j:j+4], "big"), path)
        i = j+4
    require(i == len(raw), path)


def verify(root, experiment):
    views = images = 0

    def read(name):
        return json.loads((root/(name+".json")).read_text(encoding="utf-8"))

    def rows(name, count):
        with (root/(name+".csv")).open(encoding="utf-8") as stream:
            data = list(csv.DictReader(stream))
        require(len(data) == count, name)
        return data

    for path in sorted(root.rglob("*.json")):
        info = json.loads(path.read_text(encoding="utf-8"))
        if path.parent == root/"ablation":
            continue
        check(info)
        data = info["literature"]
        if "sasian2007" in data:
            compare(data, spread_model="figure", scale=113)
            require(data["wavelengths_nm"] == [519,521], "Unexpected wavelengths")
        m = info["literature"]
        if "sasian2007" in m:
            frames = m["sasian2007"]
            require(len(frames) == m["frames"]*m["axes"], path)
            for i, frame in enumerate(frames):
                views += 1
                require(0 < frame["hits"] <= m["width"]**2, path)
                tilt = 0 if m["frames"] == 1 else m["tilt"]*(2*(i % m["frames"])/(m["frames"]-1)-1)
                compare(frame, tilt=tilt)
                if m["images"]:
                    for layer in ("aset", "forward", "reverse", "rings", "sectors"):
                        validate_png(path.with_name(f"{path.stem}-paper-{i}-{layer}.png"), m["width"])
                        images += 1
        if m["images"] and "gia2001" in m:
            validate_png(path.with_name(path.stem+"-vfi.png"), m["width"])
            images += 1
    print(views, "primary views and", images, "literature maps checked")

    wlr = rows("wlr", len(WLR))
    for row, (name, (published, changes)) in zip(wlr, WLR.items()):
        result = read("wlr-"+name)
        w = result["literature"]["gia1998"]
        compare(row, case=name, published=published, wlr=w["wlr"], se=w["standard_error"],
                difference=w["wlr"]-published, **result["geometry"])
        compare(w, samples=524288, seed=42)
        compare(result["geometry"], girdle_facets=64, **changes)
    errors = [abs(float(x["difference"])) for x in wlr]
    print(f"WLR mean absolute error {statistics.mean(errors):.7f}, maximum {max(errors):.7f}")
    for r in rows("sampling", 8):
        obj = read(f"convergence/{r['case']}-{r['samples']}")["literature"]["gia1998"]
        compare(r, seed=obj["seed"], samples=obj["samples"], wlr=obj["wlr"], se=obj["standard_error"])
    for r in rows("resolution", 6):
        v = read("convergence/tolkowsky-"+r["width"])["literature"]["sasian2007"][0]
        compare(r, hits=v["hits"], **{k: v[k] for k in ASET})

    fire = rows("fire", 25)
    for r in fire + rows("additional", 22):
        key = r["parameter"]
        x = r.get("value", r.get("percent"))
        report = read(f"fire-{key}-{x}")
        compare(report["geometry"], **{key: float(x)/(100 if "percent" in r else 1)})
        d = report["literature"]["gia2001"]
        compare(r, index=d["dclr_proxy"], integral=d["arc_integral"], residual=d["max_residual"])
    values = {int(r["percent"]): float(r["index"]) for r in fire if r["parameter"] == "lower_half"}
    print("Streak proxy change 45→85, 85→95",
          *(f"{values[j]/values[i]-1:+.3%}" for i, j in ((45, 85), (85, 95))))

    centre = read("tolkowsky")["literature"]["sasian2007"][3]
    for row, (name, target) in zip(rows("aset", 4), ASET.items()):
        compare(row, band=name, published=target, area=centre[name], delta_pp=100*(centre[name]-target))
        print(f"Figure 9 {name} {centre[name]:.3%}, deviation {float(row['delta_pp']):+.3f} pp")
    for i, r in enumerate(rows("matrix", 390)):
        j, p = divmod(i, 26)
        data = read(f"matrix/c{j}-p{p}")
        compare(data["geometry"], crown=24.5+j, pavilion=38.5+.2*p)
        v = data["literature"]["sasian2007"][0]
        compare(r, crown=24.5+j, pavilion=38.5+.2*p, over_6_4=v["forward"][3], **{k: v[k] for k in ASET})

    # Keep the paper's qualitative selection distinct from numerical summaries.
    tilts = rows("tilts", 210)
    by_cut = []
    for j in range(15):
        for side, line in enumerate(("main", "anti")):
            c, p = 24.5+j, 40.7+(1 if side else -1)*.2*(j-10)
            data = read(f"tilts/{line}-{j}")
            compare(data["geometry"], crown=c, pavilion=p)
            start = j*14+side*7
            series = tilts[start:start+7]
            for r, v in zip(series, data["literature"]["sasian2007"]):
                compare(r, line=line, crown=c, pavilion=p, tilt=v["tilt"], over_6_4=v["forward"][3],
                        scan_area=sum(v["azimuth"]), **{k: v[k] for k in ASET})
            means = {k: statistics.mean(float(r[k]) for r in series)
                     for k in (*ASET, "over_6_4", "scan_area")}
            by_cut.append(dict(line=line, crown=c, pavilion=round(p, 1),
                               selected_in_paper=(line == "main" and 9 <= j <= 12), **means))
    write_csv(root/"by-cut.csv", by_cut)
    main = [r for r in by_cut if r["line"] == "main"]
    ordered = sorted(main, key=lambda r: r["leakage"])
    print("Main line mean leakage ranks (ascending) for the four published choices",
          [(r["crown"], ordered.index(r)+1) for r in main if r["selected_in_paper"]])

    for i, r in enumerate(rows("figure37", 315)):
        col, frame = divmod(i, 21)
        data = read(f"figure37/column-{col}")
        c, p, tilt = 24.5+col, 42.7-.2*col, 3*frame-30
        compare(data["geometry"], crown=c, pavilion=p)
        v = data["literature"]["sasian2007"][frame]
        compare(v, tilt=tilt)
        compare(r, crown=c, pavilion=p, tilt=tilt, over_6_4=v["forward"][3], **{k:v[k] for k in ASET})

    if experiment is None:
        return
    lengths = rows("lower-halves", 10)
    controls = rows("ablation", 10)
    for i, (name, row) in enumerate(zip(("oec", "round"), rows("finalists", 2))):
        report = read(name)
        compare(row, **summary(name, report))
        opt = json.loads((experiment/(name+"-local.json")).read_text())["optimization"]
        winner = next(c for c in opt["candidates"] if c["id"] == opt["winner_id"])
        fields = ("table", "crown", "pavilion", "culet", "lower_half")
        compare(report["geometry"], girdle_facets=16, **{k: winner[k] for k in fields})
        require(report["profile"] == "native" and report["literature"]["axes"] == 2, name)
        for j, pct in enumerate((40, 50, 60, 75, 85)):
            stem = f"{name}-{pct}"
            other = read(stem)
            fixed = {k: winner[k] for k in fields}
            fixed["lower_half"] = pct/100
            compare(other["geometry"], **fixed)
            dclr = other["literature"]["gia2001"]["dclr_proxy"]
            compare(lengths[i*5+j], name=name, lower_half=pct/100, index=dclr)
            if math.isclose(pct/100, winner["lower_half"]):
                compare(row, dclr_proxy=dclr)
            scene = read("ablation/"+stem)
            compare(scene["cut_parameters"], table_ratio=fixed["table"], crown_angle_deg=fixed["crown"],
                    pavilion_angle_deg=fixed["pavilion"], culet_ratio=fixed["culet"], lower_half_ratio=pct/100)
            m = scene["performance"]
            require(m["paths"] == 2*48*48*64*42 and not m["depth_terminated"], stem)
            compare(controls[i*5+j], name=name, lower_half=pct/100, fire=m["fire"], light_return=m["return"],
                    motion=m["rocking"]["motion"], extinction=m["extinction"], worst_window=m["worst_window"])
    print("Finalists and 10 controlled comparisons agree with the experimental geometry and raw results")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("papers", type=Path)
    cli.add_argument("--study", type=Path)
    args = cli.parse_args()
    verify(args.papers, args.study)
