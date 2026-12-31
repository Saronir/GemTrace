#!/usr/bin/env python3
"""Run the two matched orientation sweeps from the v0.22 viewer presets."""
import argparse
import csv
import json
from pathlib import Path
import subprocess

if __package__:
    from . import viewer
else:
    import viewer


def sweep(binary, output, side, spp, threads):
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for material in viewer.pleochroism.PROFILES:
        supplied = viewer.starting_view(material)["values"]
        del supplied["resolution"]
        supplied.update(width=side, height=side, spp=spp, threads=threads)
        for angle in (0, 45, 90):
            supplied["optic-axis-elevation"] = angle
            _, params = viewer.validate_request({"phase": "final", "parameters": supplied})
            png = output / f"{material}-{angle}.png"
            subprocess.run(viewer.render_command(binary, params, png), check=True)
            report = json.loads(png.with_suffix(".json").read_text(encoding="utf-8"))
            stats = report["statistics"]
            terms = sum(stats[k] for k in ("escaped", "roulette_terminated", "absorbed_underflow"))
            if (report["version"] != viewer.VERSION or not report["crystal"]["pleochroism_active"]
                    or report["render"]["optic_axis_elevation_deg"] != angle
                    or report["compute"]["backend"] != "cpu" or report["compute"]["precision"] != "double"
                    or stats["depth_terminated"] or stats["medium_errors"] or terms != stats["paths"]
                    or stats["paths"] != side * side * spp or not stats["crystal_mode_conversions"]):
                raise ValueError(f"Check failed for {png}")
            results.append({"material": material, "axis_elevation": angle,
                            **{k: stats[k] for k in ("paths", "crystal_ordinary_segments",
                              "crystal_extraordinary_segments", "crystal_mode_conversions",
                              "medium_errors", "depth_terminated")}})
    with (output / "sweep.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    print(f"Checked {len(results)} renders and {sum(r['paths'] for r in results):,} paths.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    parser.add_argument("--output", type=Path, default=Path("results/axes"))
    parser.add_argument("--side", type=int, default=256)
    parser.add_argument("--spp", type=int, default=384)
    parser.add_argument("--threads", type=int, default=viewer.DEFAULTS["threads"])
    sweep(**vars(parser.parse_args()))
