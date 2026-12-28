#!/usr/bin/env python3
"""Check the 28 rounded proportion sets in Reinitz et al. (2001), Table 2.

The inputs describe real stones. The two optical columns are calculated
quantities. Freeze the model and the single normalization before this check.
"""

import argparse
import csv
import json
import math
from pathlib import Path
import statistics as st
import subprocess

from reproduce import check, write_csv

DATA = Path(__file__).parent / "reference/gia-stones.csv"
ANCHOR = 3.58  # Fig. 10, reference cut. The four printed curves are rounded.


def summary(rows, prediction, target):
    x = [row[prediction] for row in rows]
    y = [row[target] for row in rows]
    errors = [a - b for a, b in zip(x, y)]
    return dict(
        model=prediction,
        n=len(rows),
        bias=st.mean(errors),
        mae=st.mean(map(abs, errors)),
        rmse=math.sqrt(st.mean(e * e for e in errors)),
        pearson=st.correlation(x, y),
        largest=max(map(abs, errors)),
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    cli.add_argument("--output", type=Path)
    cli.add_argument("--lower-reference", choices=("center", "vertex"), default="center")
    cli.add_argument("--threads", type=int, default=2)
    cli.add_argument("--read-only", action="store_true")
    args = cli.parse_args()
    vertex = args.lower_reference == "vertex"
    root = args.output or Path("results/vertex" if vertex else "results/stones")
    root.mkdir(parents=True, exist_ok=True)

    def run(label, values, spots=False):
        path = root / (label + ".json")
        if not args.read_only:
            cmd = [
                str(args.binary.resolve()),
                "literature",
                "--profile",
                "gia",
                "--threads",
                str(args.threads),
                "--lower-reference",
                args.lower_reference,
                "--method",
                "all",
                "--width",
                "256" if spots else "32",
                "--samples",
                "131072",
                "--images",
                "on" if spots else "off",
                "--spots",
                "on" if spots else "off",
                "--output",
                str(path),
            ]
            for field, value in values.items():
                cmd.extend(("--" + field.replace("_", "-"), str(value)))
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        r = json.loads(path.read_text())
        check(r)
        if r["literature"].get("lower_reference", "center") != args.lower_reference:
            raise ValueError("Unexpected lower-half convention in " + label)
        if vertex:
            lower = values["lower_half"] * (1 - values["culet"] / math.cos(math.pi / 8))
            values = dict(values, lower_half=lower)
        if (
            r["profile"] != "gia"
            or r["literature"]["gia1998"]["samples"] != 131072
            or any(not math.isclose(r["geometry"][k], v) for k, v in values.items())
        ):
            raise ValueError("Wrong geometry or sample count for " + label)
        return r["literature"]

    standard = run(
        "reference",
        dict(table=0.56, crown=34, pavilion=40.5, star=0.5, lower_half=0.75, girdle=0.03, culet=0.005),
    )
    f0 = standard["gia2001"]
    rows = []
    with DATA.open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            name = row["id"]
            values = {
                k: float(row[k]) / (1 if k in ("crown", "pavilion") else 100)
                for k in ("table", "crown", "pavilion", "star", "lower_half", "girdle", "culet")
            }
            # At 6.5 mm, the RD01 mesh has volume 57.7054 mm³. Scale its
            # diameter to 0.61 ct using the built-in density of 3.515 g/cm³.
            if name == "RD01":
                values["diameter"] = 5.4868
            data = run(name, values, name == "RD01")
            f = data["gia2001"]
            rows.append(
                dict(
                    stone=name,
                    wlr=float(row["wlr"]),
                    model_wlr=data["gia1998"]["wlr"],
                    dclr=float(row["dclr"]),
                    model_dclr=ANCHOR * f["dclr_proxy"] / f0["dclr_proxy"],
                    legacy_dclr=ANCHOR * f["legacy_proxy"] / f0["legacy_proxy"],
                )
            )
            print(name, flush=True)
    if len({x["stone"] for x in rows}) != 28:
        raise ValueError("Incomplete Table 2")
    write_csv(root / "comparison.csv", rows)
    errors = [
        summary(rows, k, t)
        for k, t in (("model_wlr", "wlr"), ("legacy_dclr", "dclr"), ("model_dclr", "dclr"))
    ]
    write_csv(root / "errors.csv", errors)
    for row in errors:
        print(row)


if __name__ == "__main__":
    main()
