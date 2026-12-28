#!/usr/bin/env python3
"""Make an offline, synchronized viewer for compare_cuts.py output."""
import argparse
import csv
import json
from base64 import b64encode
from pathlib import Path
import zlib


def encoded_png(path):
    """Losslessly repackage the single uncompressed IDAT written by GemTrace."""
    raw = path.read_bytes()
    if raw.count(b"IDAT") == 1:
        i = raw.index(b"IDAT")
        size = int.from_bytes(raw[i-4:i], "big")
        stream = zlib.compress(zlib.decompress(raw[i+4:i+4+size]))
        block = b"IDAT"+stream
        raw = (raw[:i-4]+len(stream).to_bytes(4, "big")+block+
               zlib.crc32(block).to_bytes(4, "big")+raw[i+8+size:])
    return "data:image/png;base64," + b64encode(raw).decode("ascii")


def paper_section(root, photos=None):
    def number(value):
        try:
            return float(value)
        except ValueError:
            return value

    def maps(name, frame=0):
        stem = f"{name}-paper-{frame}"
        return {k: encoded_png(root/f"{stem}-{k}.png")
                for k in ("aset", "forward", "reverse", "rings", "sectors")}

    data = {}
    for key in ("finalists", "fire", "additional", "wlr", "aset", "matrix",
                "tilts", "figure37", "lower-halves", "ablation", "sampling", "resolution"):
        with (root/(key+".csv")).open(encoding="utf-8") as source:
            data[key] = [{k: number(v) for k, v in row.items()} for row in csv.DictReader(source)]
    if [r["name"] for r in data["finalists"]] != ["oec", "round"]:
        raise ValueError("Expected the two optimized cuts")
    for key in ("lower-halves", "ablation"):
        if [(r["name"], r["lower_half"]) for r in data[key]] != [
                (k, x) for k in ("oec", "round") for x in (.40, .50, .60, .75, .85)]:
            raise ValueError("Mismatched lower-half controls")
    if len(data["matrix"]) != 390 or len(data["tilts"]) != 210 or len(data["figure37"]) != 315:
        raise ValueError("Incomplete study grids")
    for r in data["matrix"] + data["tilts"]:
        j = round(r["crown"] - 24.5)
        if "line" in r:
            frame = round((r["tilt"]+15)/5)
            r["maps"] = maps(f"tilts/{r['line']}-{j}", frame)
        else:
            i = round((r["pavilion"]-38.5)*5)
            r["maps"] = maps(f"matrix/c{j}-p{i}")
    for r in data["figure37"]:
        col = round(r["crown"] - 24.5)
        frame = round((r["tilt"] + 30)/3)
        r["tilt"] = 3*frame - 30
        r["maps"] = maps(f"figure37/column-{col}", frame)
    for r in data["finalists"]:
        r["maps"] = maps(r["name"], 3)
        r["maps"]["vfi"] = encoded_png(root/(r["name"]+"-vfi.png"))
    data["examples"] = [maps("fig-"+key) for key in ("old", "modern", "thin")]
    if photos:
        for key, count in (("gia-photos", 30), ("gia-ranks", 21), ("aperture", 48)):
            with (photos/(key+".csv")).open(encoding="utf-8") as source:
                data[key] = [{k: number(v) for k, v in row.items()} for row in csv.DictReader(source)]
            if len(data[key]) != count:
                raise ValueError("Incomplete photo comparison "+key)
        for row in data["aperture"]:
            stem = "lens-{:.0f}-{:.0f}-f{:.0f}.png".format(row["lens"], row["samples"], row["stop"])
            row["png"] = encoded_png(photos/stem)
    section = Path(__file__).with_name("paper_section.html").read_text(encoding="utf-8")
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    return section.replace("__PAPERS__", payload)


def make_report(root: Path, output: Path, papers=None, photos=None):
    def read(name):
        return json.loads((root / (name + ".json")).read_text(encoding="utf-8"))

    def png(name):
        return encoded_png(root / (name + ".png"))

    def stone(name):
        report = read(name)
        m = report["performance"]
        r = m["rocking"]
        for index, pane in enumerate(r["panes"]):
            stem = f"{name}-pane-{index}"
            if "optics" in m:
                pane["forward"] = m["optics"]["views"][pane["axis"]*r["frames"]+pane["frame"]]["forward"]
            pane["film"] = png(stem)
            pane["heat"] = png(stem + "-change")
        data = {"p": report["cut_parameters"], "g": report["geometry"], "m": m, "render": report["render"]}
        if name.endswith("-final"):
            prefix = name[:-6]
            if (root / (prefix + "-maps.json")).is_file():
                data["aset"] = png(prefix + "-maps-aset")
                data["tolerance"] = read(prefix + "-tolerance")["tolerance"]
                search = read(prefix)["optimization"]
                data["search"] = {k: search[k] for k in ("grid_feasible", "winner_id", "risk", "objective")}
                data["search"]["n"] = len(search["candidates"])
                if search["objective"] == "multi":
                    # Include raw numbers only. Each of the two passes has
                    # its own sampling resolution and its own frontier.
                    data["pool"] = []
                    for row in search["candidates"]:
                        if not row["eligible"]:
                            continue
                        shape = {k: row[k] for k in ("id","table","crown","pavilion","culet","lower_half")}
                        for stage in ("metrics", "confirmation"):
                            if stage not in row:
                                continue
                            a = row[stage]
                            o, arc = a["optics"], a["rocking"]
                            data["pool"].append(dict(**shape, stage=stage,
                                index=[o.get("index_forward", o["forward"]),
                                       min(v.get("index_forward", v["forward"]) for v in o["views"])],
                                mean=[o["wlr"],o["forward"],a["fire"],arc["motion"]],
                                low=[o["wlr"],o["min_forward"],arc["min_fire"],arc["min_motion"]]))
        return data

    pairs = {}
    for key, label in [("-local-final", "Refined cuts"), ("-final", "First search"),
                       ("-local-repeat", "Refined · second yaw"), ("-repeat", "First · second yaw")]:
        if all((root / (cut + key + ".json")).is_file() for cut in ("oec", "round")):
            pairs[label] = [stone(cut + key) for cut in ("oec", "round")]
    pairs["Previous OEC vs reference"] = [stone("previous-final"), stone("reference-final")]
    pairs["Original cuts"] = [stone("classic-final"), pairs["Previous OEC vs reference"][1]]
    for stones in pairs.values():
        def signature(row):
            return [(p["light"], p["axis"], p["frame"], p["tilt"], p["yaw"], p["elevation"])
                    for p in row["m"]["rocking"]["panes"]]
        if signature(stones[0]) != signature(stones[1]):
            raise ValueError("Cannot synchronize mismatched viewing sequences")
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    if papers:
        section = paper_section(papers, photos)
        for study in ("oec", "round"):
            reference = read(study + "-local-final")["cut_parameters"]
            actual = json.loads((papers/(study+".json")).read_text())["geometry"]
            for key, field in (("table", "table_ratio"), ("culet", "culet_ratio"),
                               ("crown", "crown_angle_deg"), ("pavilion", "pavilion_angle_deg"),
                               ("lower_half", "lower_half_ratio"), ("girdle", "girdle_ratio"),
                               ("diameter", "diameter_mm")):
                if abs(reference[field]-actual[key]) > 1e-10:
                    raise ValueError("Paper study and rocking experiment use different cuts")
        template = template.replace("<!--papers-->", section).replace("<!--jump-->",
            '<a style="color:var(--new)" href="#papers">Reference papers and optical maps ↓</a>')
    payload = json.dumps(pairs, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("__STUDIES__", payload), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--output", type=Path, default=Path("rocking-study.html"))
    parser.add_argument("--papers", type=Path, help="Complete reproduce.py results for these finalists")
    parser.add_argument("--photos", type=Path, help="Optional compare_photos.py results")
    args = parser.parse_args()
    if args.photos and not args.papers:
        parser.error("--photos requires --papers")
    make_report(args.results, args.output, args.papers, args.photos)
