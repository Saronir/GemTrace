#!/usr/bin/env python3
"""Make an offline, synchronized viewer for compare_cuts.py output."""
import argparse
from base64 import b64encode
import json
from pathlib import Path


def make_report(root: Path, output: Path):
    def read(name):
        return json.loads((root / (name + ".json")).read_text(encoding="utf-8"))

    def png(name):
        return "data:image/png;base64," + b64encode((root / (name + ".png")).read_bytes()).decode("ascii")

    def stone(name):
        report = read(name)
        m = report["performance"]
        r = m["rocking"]
        for index, pane in enumerate(r["panes"]):
            stem = f"{name}-pane-{index}"
            pane["film"] = png(stem)
            pane["heat"] = png(stem + "-change")
        data = {"p": report["cut_parameters"], "g": report["geometry"], "m": m, "render": report["render"]}
        if name.endswith("-final"):
            prefix = name[:-6]
            if (root / (prefix + "-maps.json")).is_file():
                data["aset"] = png(prefix + "-maps-aset")
                data["tolerance"] = read(prefix + "-tolerance")["tolerance"]
                search = read(prefix)["optimization"]
                data["search"] = {k: search[k] for k in ("grid_feasible", "winner_id", "risk")}
                data["search"]["n"] = len(search["candidates"])
        return data

    pairs = {}
    for key, label in [("-local-final", "Refined cuts"), ("-final", "First search"),
                       ("-local-repeat", "Refined · second yaw"), ("-repeat", "First · second yaw")]:
        if (root / ("oec" + key + ".json")).is_file():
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
    payload = json.dumps(pairs, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace("__STUDIES__", payload), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("--output", type=Path, default=Path("rocking-study.html"))
    args = parser.parse_args()
    make_report(args.results, args.output)
