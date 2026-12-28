#!/usr/bin/env python3
"""Run the paper benchmarks and cross-score the independently optimized finalists."""
import argparse
import csv
import json
import math
import statistics
import subprocess
from pathlib import Path

# Hemphill et al. (1998), figures 4 and 5, text near figure 7 and table 1.
# The printed value for the reference is 0.282 in Fig. 5 and 0.283 in text.
WLR = {
    "reference": (0.283, {}),
    "crown25": (0.299, {"crown": 25}),
    "crown35": (0.282, {"crown": 35}),
    "crown45": (0.220, {"crown": 45}),
    "pavilion38": (0.272, {"pavilion": 38}),
    "pavilion43": (0.270, {"pavilion": 43}),
    "ridge": (0.288, {"table": .65, "crown": 23}),
    "australian": (0.281, {"crown": 33.75, "pavilion": 39.66}),
    "watermeyer": (0.279, {"table": .61, "pavilion": 41}),
    "suzuki": (0.252, {"crown": 41.1, "pavilion": 38.7}),
}
# Sasian et al. (2007), figure 9 and section 5.1. The table-53% matrix
# intersection and the reported finalists use P40.7 (not the P41.7 typo).
ASET = dict(middle=.670, high=.205, low=.072, leakage=.053)


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        out = csv.DictWriter(stream, list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def check(report):
    def equal(a, b):
        if not math.isclose(a, b, abs_tol=1e-10):
            raise ValueError(f"Energy or area closure failed ({a} vs {b})")

    if report["version"] != "0.16.0":
        raise ValueError("Rebuild GemTrace before running this study")
    data = report["literature"]
    if "gia1998" in data:
        w = data["gia1998"]
        equal(sum(w[k] for k in ("glare", "crown", "other", "residual")), 1)
        if not 0 <= w["wlr"] <= w["crown"] <= 1 or w["residual"] > .002:
            raise ValueError("Check WLR sampling and unresolved paths")
    if "gia2001" in data:
        f = data["gia2001"]
        if (not 0 < f["dclr_proxy"] < math.inf or not 0 < f["legacy_proxy"] < math.inf
                or f["max_residual"] > .01):
            raise ValueError("Check streak integration and beam cutoffs")
    for v in data.get("sasian2007", []):
        equal(sum(v[k] for k in ASET)+v["unresolved"], 1)
        if v["unresolved"] > 0:
            raise ValueError("Unresolved ray in reference projection")
        for sense in ("forward", "reverse"):
            equal(sum(v[sense])+v["invalid_"+sense]+v["leakage"]+v["unresolved"], 1)
            if data["spread_model"] != "legacy":
                fraction = v["index_"+sense]
                if not 0 <= fraction <= v[sense][3] + 1e-12:
                    raise ValueError("Invalid index-ratio area")
                if data["spread_model"] == "index":
                    equal(fraction, v[sense][3])
        equal(sum(v["azimuth"]), sum(v["radial"]))
        if sum(v["azimuth"]) > v["middle"] + 1e-9:
            raise ValueError("Scan extends outside its allowed sector")


def summary(name, report):
    m = report["literature"]
    frames = m["sasian2007"]
    centre = frames[m["frames"]//2]
    return {"name": name, **report["geometry"], "wlr": m["gia1998"]["wlr"],
            "se": m["gia1998"]["standard_error"], "dclr_proxy": m["gia2001"]["dclr_proxy"],
            **{k: centre[k] for k in ASET},
            "mean_middle": statistics.mean(v["middle"] for v in frames),
            "mean_over_6_4": statistics.mean(v["forward"][3] for v in frames),
            "max_leakage": max(v["leakage"] for v in frames)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    cli.add_argument("--output", type=Path, default=Path("results/papers"))
    cli.add_argument("--study", type=Path, help="Directory produced by compare_cuts.py --refine")
    cli.add_argument("--threads", type=int, default=4)
    cli.add_argument("--section", choices=("all", "gia", "sasian", "curves", "finalists", "ablation", "convergence", "figure37"), default="all")
    args = cli.parse_args()
    root = args.output
    root.mkdir(parents=True, exist_ok=True)
    if args.section in ("finalists", "ablation") and not args.study:
        cli.error("Supply --study to compare finalists")

    def run(name, profile, method="all", images=False, **opts):
        path = root/(name+".json")
        command = [str(args.binary.resolve()), "literature", "--profile", profile,
                   "--method", method, "--images", "on" if images else "off",
                   "--threads", str(args.threads), "--output", str(path)]
        for k, v in opts.items():
            command.extend(("--"+k.replace("_", "-"), str(v)))
        subprocess.run(command, stdout=subprocess.DEVNULL, check=True)
        report = json.loads(path.read_text())
        check(report)
        return report

    if args.section in ("gia", "all"):
        matches = []
        for key, (target, geometry) in WLR.items():
            report = run("wlr-"+key, "gia", "wlr", samples=524288, **geometry)
            m = report["literature"]["gia1998"]
            matches.append(dict(case=key, published=target, wlr=m["wlr"], difference=m["wlr"]-target,
                                se=m["standard_error"], **report["geometry"]))
            print(key, m["wlr"], "published", target, flush=True)
        write_csv(root/"wlr.csv", matches)
        # Reinitz et al. Fig. 10. Vary one dimension about Table 1.
        rows = []
        for key, values in (("lower_half", range(45, 96, 5)), ("table", range(54, 69, 2)),
                            ("culet", (0, 2, 5, 10, 15, 20))):
            for pct in values:
                f = run(f"fire-{key}-{pct}", "gia", "dclr", **{key: pct/100})["literature"]["gia2001"]
                rows.append(dict(parameter=key, percent=pct, index=f["dclr_proxy"], integral=f["arc_integral"], residual=f["max_residual"]))
                print(key, pct, f["dclr_proxy"], flush=True)
        write_csv(root/"fire.csv", rows)
        run("gia", "gia", images=True, width=320, samples=524288, seed=271)
    if args.section in ("curves", "gia", "all"):
        # Additional slices through panels A, B, D and F. Panel D uses
        # the reference crown only. The primary comparisons are C, E and G.
        rows = []
        for field, values in (("crown", (16, 24, 34, 38, 46)),
                              ("pavilion", (36, 38.5, 40.5, 42, 45)),
                              ("star", (.35, .45, .50, .56, .64, .70, .74)),
                              ("girdle", (.018, .024, .03, .038, .044))):
            for x in values:
                q = run(f"fire-{field}-{x}", "gia", "dclr", **{field: x})["literature"]["gia2001"]
                rows.append(dict(parameter=field, value=x, index=q["dclr_proxy"], integral=q["arc_integral"],
                                 residual=q["max_residual"]))
                print(field, x, q["dclr_proxy"], flush=True)
        write_csv(root/"additional.csv", rows)
    if args.section in ("sasian", "all"):
        v = run("tolkowsky", "sasian", images=True, frames=7, width=384, samples=524288)
        primary = v["literature"]["sasian2007"][3]
        write_csv(root/"aset.csv", [dict(band=k, published=t, area=primary[k],
                                         delta_pp=(primary[k]-t)*100) for k, t in ASET.items()])
        for k, lower, star in (("old", .60, .35), ("modern", .80, .50), ("thin", .90, .50)):
            run("fig-"+k, "sasian", "sasian", True, width=320, lower_half=lower, star=star)
        grid, tilts = [], []
        # Fig. 23 and the 15x7 main and anti-cutter line tilt studies.
        for j in range(15):
            c = 24.5+j
            for i in range(26):
                p = round(38.5+.2*i, 1)
                m = run(f"matrix/c{j}-p{i}", "sasian", "sasian", True, width=64,
                        crown=c, pavilion=p)["literature"]["sasian2007"][0]
                grid.append(dict(crown=c, pavilion=p, **{k: m[k] for k in ASET}, over_6_4=m["forward"][3]))
            for label, slope in (("main", -1), ("anti", 1)):
                p = round(40.7+slope*.2*(j-10), 1)
                data = run(f"tilts/{label}-{j}", "sasian", "sasian", True, width=144,
                           frames=7, crown=c, pavilion=p)["literature"]
                for m in data["sasian2007"]:
                    tilts.append(dict(line=label, crown=c, pavilion=p, tilt=m["tilt"],
                                      **{k: m[k] for k in ASET}, over_6_4=m["forward"][3],
                                      scan_area=sum(m["azimuth"])))
            print("Matrix column", c, flush=True)
        write_csv(root/"matrix.csv", grid)
        write_csv(root/"tilts.csv", tilts)

    if args.section in ("figure37", "all"):
        # Full 21 x 15 matrix. Keep separate from the seven-frame sweeps
        # used by the interactive report and the optimizer.
        rows = []
        for j in range(15):
            c, p = 24.5+j, round(42.7-.2*j, 1)
            data = run(f"figure37/column-{j}", "sasian", "sasian", True, width=64,
                       frames=21, tilt=30, crown=c, pavilion=p)["literature"]
            for i, v in enumerate(data["sasian2007"]):
                if abs(v["tilt"] - (3*i-30)) > 1e-10:
                    raise ValueError("Incorrect Fig. 37 tilt")
                rows.append(dict(crown=c, pavilion=p, tilt=v["tilt"], **{k:v[k] for k in ASET},
                                 over_6_4=v["forward"][3]))
        write_csv(root/"figure37.csv", rows)
    if args.section in ("convergence", "all"):
        samples, areas = [], []
        for key in ("reference", "ridge"):
            target, geometry = WLR[key]
            for size in (32768, 131072, 524288, 2097152):
                report = run(f"convergence/{key}-{size}", "gia", "wlr",
                             samples=size, seed=3701, **geometry)
                w = report["literature"]["gia1998"]
                samples.append(dict(case=key, samples=size, seed=3701, published=target,
                                    wlr=w["wlr"], se=w["standard_error"], difference=w["wlr"]-target))
                print("Convergence", key, size, w["wlr"], flush=True)
        for width in (64, 144, 256, 384, 768, 1024):
            data = run(f"convergence/tolkowsky-{width}", "sasian", "sasian", width=width)
            v = data["literature"]["sasian2007"][0]
            areas.append(dict(width=width, hits=v["hits"], **{key: v[key] for key in ASET},
                              over_6_4=v["forward"][3], invalid=v["invalid_forward"]))
        write_csv(root/"sampling.csv", samples)
        write_csv(root/"resolution.csv", areas)

    def finalist(k):
        r = json.loads((args.study/(k+"-local.json")).read_text())
        opt = r["optimization"]
        best = next(row for row in opt["candidates"] if row["id"] == opt["winner_id"])
        if r["version"] != "0.16.0" or r["material"] != "diamond" or opt["objective"] not in ("fire", "multi"):
            raise ValueError("Expected fresh v0.16.0 matched optimization reports")
        params = {field: best[field] for field in ("table", "crown", "pavilion", "culet", "lower_half")}
        return dict(params, cut=r["cut"], diameter=r["cut_parameters"]["diameter_mm"],
                    girdle=r["cut_parameters"]["girdle_ratio"])

    lengths = (.40, .50, .60, .75, .85)
    if args.study and args.section in ("all", "finalists"):
        rows, controls = [], []
        for k in ("oec", "round"):
            params = finalist(k)
            view = run(k, "native", images=True, samples=524288, frames=7, axes=2,
                       tilt=8, yaw=25, width=256, **params)
            rows.append(summary(k, view))
            print("Scored", k, rows[-1], flush=True)
            for length in lengths:
                params["lower_half"] = length
                f = run(f"{k}-{int(length*100)}", "native", "dclr", **params)["literature"]["gia2001"]
                controls.append(dict(name=k, lower_half=length, index=f["dclr_proxy"]))
        write_csv(root/"finalists.csv", rows)
        write_csv(root/"lower-halves.csv", controls)

    if args.study and args.section in ("all", "ablation"):
        sweep = []
        folder = root/"ablation"
        folder.mkdir(exist_ok=True)
        for name in ("oec", "round"):
            params = finalist(name)
            for length in lengths:
                params["lower_half"] = length
                path = folder/f"{name}-{int(length*100)}.json"
                command = [str(args.binary.resolve()), "analyze", "--output", str(path),
                           "--threads", str(args.threads), "--frames", "7", "--axes", "2", "--turn", "0",
                           "--lights", "studio,soft-window,stripboxes", "--yaw", "25", "--tilt", "8",
                           "--observer", "15", "--observer-opacity", ".75", "--elevation", "89.9",
                           "--width", "48", "--spp", "64", "--seed", "271", "--background", "dark",
                           "--max-depth", "192", "--probe-grid", "2", "--backend", "cpu"]
                for key, value in params.items():
                    command.extend(("--"+key.replace("_", "-"), str(value)))
                subprocess.run(command, stdout=subprocess.DEVNULL, check=True)
                r = json.loads(path.read_text())
                m = r["performance"]
                if r["version"] != "0.16.0" or m["depth_terminated"] or len(m["rocking"]["panes"]) != 42:
                    raise ValueError("Incomplete ablation")
                sweep.append(dict(name=name, lower_half=length, fire=m["fire"], motion=m["rocking"]["motion"],
                                  light_return=m["return"], extinction=m["extinction"],
                                  worst_window=m["worst_window"], paths=m["paths"]))
                print("Ablation", name, length, m["fire"], flush=True)
        write_csv(root/"ablation.csv", sweep)


if __name__ == "__main__":
    main()
