#!/usr/bin/env python3
"""GIA Fig. 10G sensitivity to a coupled change in culet and lower halves.

The published 1998 definition uses the centre. If a cutter held the fraction
to the nearest vertex of the culet instead, the 75% setting would imply a
different lower-half length for each stone. Do not use this alternative as a
one-factor reproduction.
"""

import argparse
import csv
import json
import math
from pathlib import Path
import statistics
import subprocess

from reproduce import check, write_csv


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    cli.add_argument("--output", type=Path, default=Path("results/figures"))
    cli.add_argument("--threads", type=int, default=2)
    cli.add_argument("--read-only", action="store_true")
    args = cli.parse_args()
    with (args.output / "curves.csv").open() as file:
        series = [r for r in csv.DictReader(file) if r["panel"] == "10G"]
    if len(series) != 6 or float(series[0]["x"]):
        raise ValueError("Run compare_figures.py first")
    rows = []
    for r in series:
        q = float(r["x"]) / 100
        # The culet width is flat-to-flat. The lower tip lies on the radial
        # line through a culet vertex and the midpoint between adjacent mains.
        lower = 0.75 * (1 - q / math.cos(math.pi / 8))
        path = args.output / f"coupled-{q:.2f}.json"
        if not args.read_only:
            subprocess.run(
                [
                    str(args.binary.resolve()),
                    "literature",
                    "--profile",
                    "gia",
                    "--method",
                    "dclr",
                    "--culet",
                    str(q),
                    "--lower-half",
                    ".75",
                    "--lower-reference",
                    "vertex",
                    "--threads",
                    str(args.threads),
                    "--images",
                    "off",
                    "--width",
                    "32",
                    "--output",
                    str(path),
                ],
                check=True,
                stdout=subprocess.DEVNULL,
            )
        report = json.loads(path.read_text())
        check(report)
        if (
            report["literature"].get("lower_reference") != "vertex"
            or report["literature"]["lower_input"] != 0.75
        ):
            raise ValueError("Missing vertex convention in " + str(path))
        for key, value in dict(
            table=0.56, crown=34, pavilion=40.5, girdle=0.03, star=0.5, culet=q, lower_half=lower
        ).items():
            if not math.isclose(report["geometry"][key], value):
                raise ValueError("Unexpected geometry in " + str(path))
        raw = report["literature"]["gia2001"]["dclr_proxy"]
        if q == 0 and not math.isclose(raw, float(series[0]["model"])):
            raise ValueError("Zero-culet controls disagree")
        rows.append(
            dict(
                culet=q,
                effective_lower=lower,
                trace=float(r["trace_y"]),
                fixed=float(r["model_y"]),
                coupled=raw / float(series[0]["model"]),
            )
        )
    write_csv(args.output / "culet-sensitivity.csv", rows)
    for field in ("fixed", "coupled"):
        print(
            field,
            "non-anchor MAE (pp)",
            100 * statistics.mean(abs(row[field] - row["trace"]) for row in rows[1:]),
        )


if __name__ == "__main__":
    main()
