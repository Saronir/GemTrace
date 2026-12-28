#!/usr/bin/env python3
"""Replay the matched v0.16.0 diamond searches and their independent checks."""
import argparse
import csv
import json
import math
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess

KEYS = ("table", "crown", "pavilion", "culet", "lower-half")
GRIDS = {
    "oec": ("old-european", (.465, 41, 40.5, .06, .50), (.065, 3, 1.5, .04, .10)),
    "round": ("round", (.56, 34.5, 40.8, .005, .80), (.02, 1.5, .6, .005, .05)),
}
CONTROLS = {
    "previous": ("old-european", (.475, 38.75, 42, .02, .40)),
    "classic": ("old-european", (.46, 40, 40.5, .06, .54)),
    "reference": ("round", (.56, 34.5, 40.8, 0, .70)),
}


def flags(values, suffix=""):
    return [x for key, value in zip(KEYS, values) for x in ("--" + key + suffix, str(value))]


def passes(m, old=False):
    return (m["return"] >= (.75 if old else .70) and m["extinction"] <= (.02 if old else .08)
            and m["worst_window"] <= .01)


def verify_run(path, result, mode, options, yaw):
    """Catch stale files when a job is resumed or a directory has mixed results."""
    flags = dict(zip(options[::2], options[1::2]))
    p = result["cut_parameters"]
    geometry = (p["table_ratio"], p["crown_angle_deg"], p["pavilion_angle_deg"], p["culet_ratio"], p["lower_half_ratio"])
    expected = [float(flags["--" + k]) for k in KEYS]
    c = result["maps" if mode == "maps" else "render"]
    ok = (result["version"] == "0.16.0" and result["cut"] == flags["--cut"]
          and result["material"] == "diamond" and p["diameter_mm"] == 6.5 and p["girdle_ratio"] == .03
          and all(math.isclose(a, b, abs_tol=1e-12) for a, b in zip(geometry, expected))
          and c["width"] == c["height"] == int(flags["--width"]) and c["yaw"] == yaw and c["elevation"] == 89.9)
    if mode == "maps":
        ok = ok and c["grid"] == 4 and path.with_name(path.stem + "-aset.png").is_file()
    else:
        r = result["performance"]["rocking"]
        ok = (ok and c["seed"] == int(flags["--seed"]) and c["spp"] == int(flags["--spp"])
              and c["backend"] == flags["--backend"] and c["precision"] == "double"
              and c["observer_deg"] == 15 and c["observer_opacity"] == .75
              and r["axes"] == 2 and r["frames"] == int(flags["--frames"])
              and [x["light"] for x in r["panes"][:3]] == flags["--lights"].split(",")
              and result["probe"]["tilt_deg"] == 8 and result["probe"]["rotation_deg"] == 0)
        if mode == "optimize":
            search = result["optimization"]
            ok = (ok and search["risk"] == .25 and search["objective"] == flags["--objective"]
                  and search["min_return"] == .70 and search["max_window"] == .01
                  and search["max_extinction"] == .08 and search["limit_scope"] == "mean"
                  and all(search[k.replace("-", "_") + "_span"] == float(flags["--"+k+"-span"]) for k in KEYS))
            if flags["--objective"] == "multi":
                ok = ok and (search["wlr_samples"] == int(flags["--wlr-samples"])
                             and search["dispersion_width"] == int(flags["--dispersion-width"]))
        if "--optics" in flags:
            opt = result["performance"].get("optics", {})
            ok = ok and opt.get("samples") == 524288 and opt.get("width") == 256 and len(opt.get("views", [])) == 14
            ok = ok and opt.get("scale") == 113 and opt.get("spread_model") == "figure"
        if "--tolerance-angle" in flags:
            ok = ok and len(result.get("tolerance", {}).get("cases", [])) == 12
    if not ok:
        raise ValueError(f"Unexpected settings or incomplete study in {path}. Choose a fresh output directory.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    parser.add_argument("--output", type=Path, default=Path("results/rocking"))
    parser.add_argument("--threads", type=int, default=4, help="CPU threads per process")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    parser.add_argument("--backend", choices=("cpu", "hip"), default="cpu")
    parser.add_argument("--refine", action="store_true", help="Refine table, crown and pavilion around both winners")
    parser.add_argument("--objective", choices=("multi", "fire"), default="multi")
    parser.add_argument("--repeat", action="store_true", help="Test both winners with a new seed and azimuth")
    parser.add_argument("--resume", action="store_true", help="Reuse completed v0.16.0 JSON in this experiment directory")
    args = parser.parse_args()
    root = args.output
    root.mkdir(parents=True, exist_ok=True)
    common = ["--threads", str(args.threads), "--max-depth", "192", "--material", "diamond",
              "--diameter", "6.5", "--girdle", ".03", "--elevation", "89.9"]
    study = ["--axes", "2", "--tilt", "8", "--turn", "0", "--lights", "studio,soft-window,stripboxes",
             "--observer", "15", "--observer-opacity", ".75", "--background", "dark",
             "--probe-grid", "2", "--backend", args.backend, "--precision", "double"]

    def run(mode, name, options, yaw=25):
        path = root / (name + ".json")
        if not (args.resume and path.is_file()):
            command = [str(args.binary.resolve()), mode, *common, "--yaw", str(yaw), *options, "--output", str(path)]
            print("Running", name, flush=True)
            with (root / (name + ".log")).open("w", encoding="utf-8") as log:
                subprocess.run(command, check=True, stdout=log)
        result = json.loads(path.read_text(encoding="utf-8"))
        verify_run(path, result, mode, options, yaw)
        return result

    def search(name):
        local = name.endswith("-local")
        if local:
            cut, mid = designs[name.removesuffix("-local")]
            spans = (.01, .75, .25, 0, 0)
        else:
            cut, mid, spans = GRIDS[name]
        optics = ["--wlr-samples", "65536" if local else "16384",
                  "--dispersion-width", "96" if local else "64"] if args.objective == "multi" else []
        result = run("optimize", name, ["--cut", cut, *flags(mid), *flags(spans, "-span"), *study,
                                       "--width", "40" if local else "20", "--spp", "32" if local else "16",
                                       "--frames", "3", "--seed", "104" if local else "42",
                                       "--objective", args.objective, *optics, "--risk", ".25", "--min-return", ".70",
                                       "--max-window", ".01", "--max-extinction", ".08",
                                       "--steps", "3", "--confirm", "5"])
        opt = result["optimization"]
        rows = opt["candidates"]
        if opt["winner_id"] is None:
            raise ValueError(f"No eligible design in {name}")
        winner = next(c for c in rows if c["id"] == opt["winner_id"])
        if not passes(winner["confirmation"]):
            raise ValueError("Winner failed confirmation")
        print(name, "original limits", sum(passes(c["metrics"], True) for c in rows),
              "rocking limits", opt["grid_feasible"], "winner", winner["id"], flush=True)
        return name, (cut, tuple(winner[k.replace("-", "_")] for k in KEYS))

    with ThreadPoolExecutor(args.jobs) as pool:
        designs = dict(pool.map(search, GRIDS))
        if args.refine:
            designs.update(pool.map(search, (k + "-local" for k in GRIDS)))
        designs.update(CONTROLS)

        def check(name):
            repeat = name.endswith("-repeat")
            cut, values = designs[name.removesuffix("-repeat")]
            stone = ["--cut", cut, *flags(values)]
            m = run("analyze", name if repeat else name + "-final", [*stone, *study, "--width", "80", "--spp", "192",
                                                 "--optics", "on", "--wlr-samples", "524288",
                                                 "--dispersion-width", "256", "--frames", "7", "--seed", "991" if repeat else "271"],
                    yaw=36.25 if repeat else 25)["performance"]
            r = m["rocking"]
            print(name, "fire", m["fire"], "passed", passes(m), flush=True)
            if name in GRIDS or name.endswith("-local"):
                run("maps", name + "-maps", [*stone, "--width", "320", "--probe-grid", "4"])
                run("analyze", name + "-tolerance", [*stone, *study, "--width", "24", "--spp", "32",
                                                      "--frames", "3", "--seed", "307",
                                                      "--tolerance-angle", ".2", "--tolerance-ratio", ".005"])
            return [name, cut, *values, *(m[k] for k in measures), *(r[k] for k in angular), *(m["optics"][k] for k in optical), passes(m), passes(m, True)]

        measures = ("fire", "return", "brightness", "extinction", "worst_window", "paths", "depth_terminated")
        angular = ("motion", "colour_change", "flash_area", "min_return", "min_fire", "max_extinction")
        optical = ("wlr", "wlr_se", "forward", "min_forward", "index_forward", "spread_model", "scale")
        names = list(designs)
        if args.repeat:
            names += [k + "-repeat" for k in list(designs) if k not in CONTROLS]
        rows = list(pool.map(check, names))
        with (root / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["name", "cut", *KEYS, *measures, *angular, *optical, "passes", "passes_original"])
            writer.writerows(rows)


if __name__ == "__main__":
    main()
