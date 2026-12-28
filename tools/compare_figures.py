#!/usr/bin/env python3
"""Resimulate seven GIA graph slices and compare them with digitized ordinates."""

import argparse
import csv
import json
import math
import statistics
import subprocess
from pathlib import Path

from reproduce import check, write_csv

# The first three panels use absolute WLR. DCLR has no common absolute
# scale. Normalize each trace once at the stated parameter, never by a fit.
# Panel G starts at a point culet, which provides the zero-size reference.
PANELS = {
    "4": ("crown", None),
    "5": ("pavilion", None),
    "6": ("table", None),
    "10A": ("crown", 34),
    "10B": ("pavilion", 40.5),
    "10E": ("lower_half", 75),
    "10G": ("culet", 0),
}


def measure(args, panel, x, field):
    fraction = field not in ("crown", "pavilion")
    value = x / 100 if fraction else x
    method = "dclr" if panel.startswith("10") else "wlr"
    path = args.output / f"fig-{panel}-{x:g}.json"
    if not args.read_only:
        cmd = [
            str(args.binary.resolve()),
            "literature",
            "--profile",
            "gia",
            "--method",
            method,
            "--images",
            "off",
            "--threads",
            str(args.threads),
            "--output",
            str(path),
            "--" + field.replace("_", "-"),
            str(value),
        ]
        if method == "wlr":
            cmd += ["--samples", "524288"]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    report = json.loads(path.read_text())
    check(report)
    geometry = dict(
        crown=34,
        pavilion=40.5,
        table=0.56,
        lower_half=0.75,
        culet=0.005,
        star=0.5,
        girdle=0.03,
        diameter=6.5,
        girdle_facets=64,
    )
    geometry[field] = value
    if (
        report["method"] != method
        or report["profile"] != "gia"
        or any(not math.isclose(v, report["geometry"][k]) for k, v in geometry.items())
    ):
        raise ValueError(f"Unexpected geometry or method in {path}")
    data = report["literature"]
    if method == "wlr":
        w = data["gia1998"]
        if w["samples"] != 524288:
            raise ValueError(f"Unexpected path count in {path}")
        return w["wlr"], w["standard_error"], w["wlr"]
    return data["gia2001"]["dclr_proxy"], None, data["gia2001"]["legacy_proxy"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("results/figures"))
    parser.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument(
        "--read-only", action="store_true", help="Recompute tables from existing JSON files"
    )
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    with (Path(__file__).parent / "reference/gia-traces.csv").open(encoding="utf-8") as stream:
        points = list(csv.DictReader(stream))
    curves, errors = [], []
    for panel, (field, anchor) in PANELS.items():
        series = []
        for row in points:
            if row["panel"] != panel:
                continue
            x = float(row["x"])
            model, se, legacy = measure(args, panel, x, field)
            series.append(
                dict(
                    panel=panel,
                    parameter=field,
                    x=x,
                    trace=float(row["trace"]),
                    model=model,
                    legacy=legacy,
                    se=se,
                    anchor=anchor,
                )
            )
        if anchor is not None:
            (reference,) = [p for p in series if p["x"] == anchor]
        for p in series:
            for k in ("model", "trace", "legacy"):
                p[k + "_y"] = p[k] if anchor is None else p[k] / reference[k]
            p["difference"] = p["model_y"] - p["trace_y"]
        # An anchor contributes zero by construction. Exclude it from the errors.
        absolute = [abs(p["difference"]) for p in series if p["x"] != anchor]
        old = [abs(p["legacy_y"] - p["trace_y"]) for p in series if p["x"] != anchor]
        errors.append(
            dict(
                panel=panel,
                units="WLR" if anchor is None else "relative index",
                n=len(absolute),
                mae=statistics.mean(absolute),
                legacy_mae=statistics.mean(old),
                rmse=math.sqrt(statistics.mean(a * a for a in absolute)),
                maximum=max(absolute),
                trace_peak=max(series, key=lambda p: p["trace"])["x"],
                model_peak=max(series, key=lambda p: p["model"])["x"],
            )
        )
        curves.extend(series)
        print(errors[-1], flush=True)
    write_csv(args.output / "curves.csv", curves)
    write_csv(args.output / "errors.csv", errors)


if __name__ == "__main__":
    main()
