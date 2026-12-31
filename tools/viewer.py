#!/usr/bin/env python3
"""Local browser controls for the GemTrace C++ renderer (Python standard library)."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
import webbrowser

if __package__:
    from . import camera, pleochroism, film_view
    from .research.firelab import view as fire_view
    from .research.stability import view as stability_view
    from .research.robustness import view as robustness_view
    from .research.certification import view as certification_view
    from .research.scintillation import view as scintillation_view
    from .research.paired import view as paired_view
    from .research.focus import view as focus_view
    from .research.validation import view as validation_view
    from .research import dashboard, decision_view, refinement_view, report as research
else:
    import camera
    import film_view
    import pleochroism
    from research.firelab import view as fire_view
    from research.stability import view as stability_view
    from research.robustness import view as robustness_view
    from research.certification import view as certification_view
    from research.scintillation import view as scintillation_view
    from research.paired import view as paired_view
    from research.focus import view as focus_view
    from research.validation import view as validation_view
    from research import dashboard, decision_view, refinement_view, report as research


ROOT = Path(__file__).resolve().parents[1]
HTML = Path(__file__).with_name("viewer.html")
VERSION = "0.30.0"
ENUMS = {
    "cut": ["round", "old-european", "emerald", "cushion", "radiant",
            "oval", "pear", "marquise", "asscher", "baguette", "trillion"],
    "material": ["diamond", "yellow-diamond", "blue-diamond", "sapphire", "ruby", *pleochroism.PROFILES,
                 "pink-spinel", "grey-spinel", "clear-spinel", "fused-silica",
                 "quartz", "amethyst", "citrine", "smoky-quartz", "calcite",
                 "moissanite", "moissanite-6h", "emerald", "aquamarine", "peridot", "garnet", "zircon"],
    "light": ["soft-window", "light-tent", "stripboxes", "dark-field", "studio", "daylight", "warm", "office", "uniform"],
    "mode": ["beauty", "normals", "pathlength", "leakage", "dolp", "docp"],
    "background": ["dark", "light", "backlit"],
    "polarization": ["on", "off"],
    "analyzer": ["none", "0", "45", "90", "135"],
    "source-polarizer": ["none", "0", "45", "90", "135"],
    "birefringence": ["off", "uniaxial"],
    "pleochroism": ["auto", "on", "off"],
    "zoning": ["off", "trans"],
    "fluorescence": ["off", "n3"],
    "illuminant": ["auto", "d65", "d50", "a", "e", "blackbody", "office"],
    "backend": ["auto", "cpu", "hip"],
    "precision": ["auto", "double", "float"],
}
DEFAULTS = {
    "observer": 0.0, "observer-opacity": 1.0,
    "zoning": "off", "silk": 0.0,
    "cut": "round", "material": "diamond", "light": "soft-window", "mode": "beauty",
    "background": "light", "width": 768, "height": 768, "spp": 512,
    "light-rotation": 0.0, "light-size": 1.0, "light-fill": 1.0, "light-softness": "auto",
    "threads": min(os.cpu_count() or 1, 16), "yaw": 25.0, "elevation": 65.0,
    "exposure": 0.0, "seed": 42, "diameter": 6.5, "ratio": 1.0,
    "table": 0.58, "crown": 34.5, "pavilion": 40.75, "girdle": 0.03,
    "culet": 0.015, "lower-half": 0.70, "corner": 0.22, "absorption-scale": 1.0, "dispersion-scale": 1.0,
    "max-depth": 96, "polarization": "on", "analyzer": "none",
    "source-polarizer": "none", "birefringence": "off", "pleochroism": "auto",
    "fluorescence": "off", "uv-power": 0.1, "visible-scale": 1.0,
    "quantum-yield": 0.5, "quenching": 0.0,
    "n3-absorption": 0.4, "uv-loss": 0.0, "visible-extinction": 0.0,
    "optic-axis-yaw": 0.0, "optic-axis-elevation": 90.0,
    "illuminant": "auto", "temperature": 6500.0,
    "backend": "auto", "precision": "auto", "device": "auto", "gpu-batch-spp": 64,
}
# Mirror default_cut_parameters() in geometry.cpp. The API and cut menu share
# this map; explicit request values still override the selected cut's defaults.
_CUT_BASE = {"ratio": 1.35, "table": 0.58, "crown": 34.5, "pavilion": 40.75,
             "girdle": 0.03, "culet": 0.015, "corner": 0.22}
CUT_DEFAULTS = {
    "round": {**_CUT_BASE, "ratio": 1.0},
    "old-european": {**_CUT_BASE, "ratio": 1.0, "table": 0.43, "crown": 40.0,
                     "pavilion": 41.0, "culet": 0.07},
    "emerald": {**_CUT_BASE, "table": 0.64, "crown": 32.0, "pavilion": 43.0},
    "cushion": {**_CUT_BASE, "table": 0.55},
    "radiant": {**_CUT_BASE, "table": 0.62},
    "oval": {**_CUT_BASE, "ratio": 1.45},
    "pear": {**_CUT_BASE, "ratio": 1.50},
    "marquise": {**_CUT_BASE, "ratio": 1.80},
    "asscher": {**_CUT_BASE, "ratio": 1.0, "table": 0.64, "crown": 32.0,
                "pavilion": 43.0, "corner": 0.30},
    "baguette": {**_CUT_BASE, "ratio": 2.0, "table": 0.64, "crown": 32.0, "pavilion": 43.0},
    "trillion": {**_CUT_BASE, "ratio": 0.90, "corner": 0.10},
}
for _cut in ("old-european", "round", "cushion", "radiant", "oval", "pear", "marquise"):
    CUT_DEFAULTS[_cut]["lower-half"] = .54 if _cut == "old-european" else .70
SEARCH_AXES = ("table", "crown", "pavilion", "culet", "lower-half")
UNIAXIAL_MATERIALS = ("sapphire", "ruby", *pleochroism.PROFILES, "quartz", "amethyst", "citrine", "smoky-quartz",
                      "calcite", "moissanite", "moissanite-6h", "emerald", "aquamarine", "zircon")
# These settings belong to the viewer and must never become renderer flags.
PREVIEW_SAMPLES = (24, 64, 128, 256)
VIEWER_DEFAULTS = {"preview-spp": 64}
# Per-control safety bounds also make accidental unbounded requests impossible.
RANGES = {
    "silk": (0, 3, float),
    "observer": (0, 60, float), "observer-opacity": (0, 1, float),
    "width": (128, 1536, int), "height": (128, 1536, int), "spp": (1, 4096, int),
    "threads": (1, 128, int), "yaw": (-3600, 3600, float),
    "elevation": (-89, 89, float), "exposure": (-8, 8, float),
    "seed": (0, 2**32 - 1, int), "diameter": (0.5, 50, float),
    "ratio": (0.6, 3.0, float), "table": (0.2, 0.85, float),
    "crown": (10, 55, float), "pavilion": (25, 60, float),
    "girdle": (0.005, 0.12, float), "culet": (0, 0.25, float), "lower-half": (.25, .90, float), "corner": (0.02, 0.45, float),
    "absorption-scale": (0, 10, float), "dispersion-scale": (0, 2, float),
    "uv-power": (0, 10, float), "visible-scale": (0, 1, float),
    "quantum-yield": (0, 1, float), "quenching": (0, 1, float),
    "n3-absorption": (0, 100, float), "uv-loss": (0, 100, float),
    "visible-extinction": (0, 100, float),
    "max-depth": (8, 256, int),
    "temperature": (500, 100000, float),
    "gpu-batch-spp": (8, 4096, int),
    "light-rotation": (-3600, 3600, float), "light-size": (0.25, 4, float),
    "light-fill": (0, 4, float), "light-softness": (0, 1, float),
    "optic-axis-yaw": (-3600, 3600, float), "optic-axis-elevation": (-90, 90, float),
}


def paper_stones():
    """Join measured proportions and simulated targets to the ten printed photo pairs."""
    folder = HTML.parent / "reference"

    def records(name):
        with (folder / name).open(encoding="utf-8") as stream:
            return {row["id"]: {k: float(v) for k, v in row.items() if k != "id"}
                    for row in csv.DictReader(stream)}

    stones = records("gia-stones.csv")
    for key, values in records("gia-photos.csv").items():
        stones[key].update(values)
    return stones


def validate_request(data):
    if not isinstance(data, dict):
        raise ValueError("Render request must be a JSON object.")
    phase = data.get("phase", "preview")
    if phase not in ("preview", "final"):
        raise ValueError("Phase must be preview or final.")
    params = dict(DEFAULTS)
    supplied = data.get("parameters", {})
    if not isinstance(supplied, dict):
        raise ValueError("Parameters must be a JSON object.")
    unknown = set(supplied) - set(DEFAULTS) - set(VIEWER_DEFAULTS)
    if unknown:
        raise ValueError("Unknown parameter: " + sorted(unknown)[0])
    selected_cut = supplied.get("cut", DEFAULTS["cut"])
    if isinstance(selected_cut, str) and selected_cut in CUT_DEFAULTS:
        params.update(CUT_DEFAULTS[selected_cut])
    preview_spp = supplied.get("preview-spp", VIEWER_DEFAULTS["preview-spp"])
    if isinstance(preview_spp, bool) or not isinstance(preview_spp, (int, float)) or preview_spp not in PREVIEW_SAMPLES:
        raise ValueError("Preview samples must be 24, 64, 128 or 256.")
    for key, value in supplied.items():
        if key in VIEWER_DEFAULTS:
            continue
        if key == "light-softness" and value == "auto":
            params[key] = "auto"
        elif key == "device":
            if value == "auto":
                params[key] = value
            elif not isinstance(value, bool) and isinstance(value, (int, str)) and re.fullmatch(r"[0-9]{1,4}", str(value)) and 0 <= int(value) <= 1023:
                params[key] = str(int(value))
            else:
                raise ValueError("Device must be auto or an integer from 0 to 1023.")
        elif key in ENUMS:
            if not isinstance(value, str) or value not in ENUMS[key]:
                raise ValueError(f"Invalid {key}.")
            params[key] = value
        else:
            low, high, kind = RANGES[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{key} must be a number.")
            if not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}.")
            if kind is int and int(value) != value:
                raise ValueError(f"{key} must be an integer.")
            params[key] = kind(value)
    if "lower-half" not in CUT_DEFAULTS[params["cut"]]:
        if "lower-half" in supplied:
            raise ValueError("This cut has no adjustable lower halves.")
        params.pop("lower-half")
    if params["backend"] == "cpu" and params["precision"] == "float":
        raise ValueError("The CPU reference renderer uses double precision.")
    if params["backend"] == "cpu" and params["device"] != "auto":
        raise ValueError("Select automatic device selection when using the CPU renderer.")
    if params["gpu-batch-spp"] % 8:
        raise ValueError("GPU batch size must be a multiple of 8.")
    if params["polarization"] == "off" and (params["analyzer"] != "none" or
            params["source-polarizer"] != "none" or params["mode"] in ("dolp", "docp")):
        raise ValueError("Enable polarization for a source polarizer, analyzer or polarization diagnostic.")
    if params["analyzer"] != "none" and params["mode"] != "beauty":
        raise ValueError("The camera analyzer applies to beauty renders; diagnostics show light before the analyzer.")
    if params["fluorescence"] == "n3":
        if params["material"] not in ("diamond", "yellow-diamond", "blue-diamond"):
            raise ValueError("N3 fluorescence requires a diamond preset.")
        if params["mode"] != "beauty" or params["birefringence"] != "off":
            raise ValueError("N3 fluorescence requires isotropic beauty mode.")
    paired = params["material"] in pleochroism.PROFILES
    if paired and "birefringence" not in supplied:
        params["birefringence"] = "uniaxial"
    if params["background"] == "backlit" and params["birefringence"] != "uniaxial":
        raise ValueError("Backlit surround requires uniaxial transport.")
    if (params["zoning"] == "trans" or params["silk"] > 0) and (
            params["material"] != "pink-sapphire" or params["birefringence"] != "uniaxial"):
        raise ValueError("Colour zoning and rutile silk require uniaxial pink sapphire.")
    if params["pleochroism"] == "on" and (not paired or params["birefringence"] != "uniaxial"):
        raise ValueError("Pleochroism requires uniaxial pink sapphire or tourmaline.")
    if params["birefringence"] == "uniaxial":
        if params["material"] not in UNIAXIAL_MATERIALS:
            raise ValueError("This material has no supported uniaxial model; choose a supported crystal or turn birefringence off.")
        if params["backend"] not in ("auto", "cpu") or params["precision"] not in ("auto", "double") or params["device"] != "auto":
            raise ValueError("Experimental uniaxial transport requires CPU double precision and automatic device selection.")
        if params["polarization"] != "on" or params["mode"] != "beauty":
            raise ValueError("Experimental uniaxial transport requires polarized transport and the beauty view.")
    if phase == "preview":
        aspect = params["width"] / params["height"]
        params["width"] = 320 if aspect >= 1 else max(128, round(320 * aspect))
        params["height"] = 320 if aspect <= 1 else max(128, round(320 / aspect))
        params["spp"] = int(preview_spp)
    return phase, params


STUDIES = ("analyze", "optimize", "maps", "literature")
SEARCH_QUALITY = {"quick": (32, 16), "standard": (40, 32), "fine": (64, 96)}
OBJECTIVES = ("balanced", "return", "fire", "window", "sparkle", "colour", "glow", "lift", "custom", "motion", "robust", "multi", "wlr", "dispersion")
METRICS = ("return", "leakage", "glare", "absorbed", "residual", "brightness", "contrast",
           "fire", "scintillation", "chroma", "extinction", "window", "worst_window",
           "interior_pixels", "probe_grid", "paths", "depth_terminated", "seconds")


UV_METRICS = ("uv_off_brightness", "uv_off_contrast", "uv_off_extinction",
              "delta_y", "delta_p10", "delta_contrast", "delta_extinction", "delta_uv_prime")


OPTICAL_METRICS = ("wlr", "wlr_se", "forward", "min_forward", "samples", "width", "index_forward", "spread_model", "scale")

ARC_METRICS = ("motion", "colour_change", "flash_area", "min_return", "min_fire",
               "min_brightness", "max_extinction", "min_motion", "max_contrast_loss")


def write_candidates(path, result):
    keys = ("id", "eligible", "rejection", "rank", "pareto", "table", "crown", "pavilion",
            "culet", "lower_half", "depth_mm", "volume_mm3", "carats", "score", "confirmed_score")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow([*keys, "selected", *METRICS, *("confirmed_" + k for k in METRICS),
                         "objective", "min_return", "max_extinction", "max_window", "grid_rank", "return_margin", "confirmed_return_margin",
                         "max_contrast_loss", *UV_METRICS, *("confirmed_" + k for k in UV_METRICS),
                         "risk", "limit_scope", *("arc_" + k for k in ARC_METRICS),
                         *("confirmed_arc_" + k for k in ARC_METRICS),
                         "min_wlr", "min_dispersion", "confirmed_pareto", *OPTICAL_METRICS,
                         *("confirmed_" + k for k in OPTICAL_METRICS)])
        floor = result["min_return"]
        for row in result["candidates"]:
            def margin(m):
                if result.get("limit_scope") == "worst":
                    return m["rocking"]["min_return"] - floor
                return m["return"] - floor
            margins = [margin(row[group]) if group in row else None
                       for group in ("metrics", "confirmation")]
            writer.writerow([*(row.get(k) for k in keys), row["id"] == result["winner_id"],
                             *(row.get(group, {}).get(k) for group in ("metrics", "confirmation") for k in METRICS),
                             result["objective"], floor, result["max_extinction"], result["max_window"],
                             row.get("grid_rank"), *margins, result["max_contrast_loss"],
                             *(row.get(group, {}).get("fluorescence", {}).get(k)
                               for group in ("metrics", "confirmation") for k in UV_METRICS),
                             result.get("risk", 0), result.get("limit_scope", "mean"),
                             *(row.get(group, {}).get("rocking", {}).get(k)
                               for group in ("metrics", "confirmation") for k in ARC_METRICS),
                             result.get("min_wlr"), result.get("min_dispersion"), row.get("confirmed_pareto"),
                             *(row.get(group, {}).get("optics", {}).get(k)
                               for group in ("metrics", "confirmation") for k in OPTICAL_METRICS)])


QUALITY = {"comparison": (80, 192), "quick": (48, 32), "standard": (96, 64), "fine": (160, 192), "reference": (256, 512)}


# Maps deliberately take only the passive optical, camera and shape controls.
MAP_KEYS = ("cut", "material", "diameter", "ratio", "table", "crown", "pavilion",
            "girdle", "culet", "lower-half", "corner", "yaw", "elevation", "absorption-scale",
            "dispersion-scale", "threads", "max-depth", "fluorescence", "visible-extinction")


def map_settings(p, study):
    if set(study) - {"size", "probe-grid", "probe-nm", "camera", "fov"}:
        raise ValueError("Unknown map option.")
    size, grid, wavelength = study.get("size", 512), study.get("probe-grid", 4), study.get("probe-nm", 550)
    if type(size) is not int or not 12 <= size <= 2048:
        raise ValueError("Choose a map size from 12 to 2048 pixels.")
    if type(grid) is not int or grid not in (1, 2, 4, 8, 16):
        raise ValueError("Choose 1, 2, 4, 8 or 16 rays per axis.")
    if type(wavelength) not in (int, float) or not 380 <= wavelength <= 780:
        raise ValueError("Choose a wavelength from 380 to 780 nm.")
    if study.get("camera", "current") not in ("face", "current"):
        raise ValueError("Unknown map camera.")
    opts = {key: p[key] for key in MAP_KEYS if key in p}
    if "fov" in study:
        if type(study["fov"]) not in (int, float) or not 5 <= study["fov"] <= 120:
            raise ValueError("Choose a field of view from 5° to 120°.")
        opts["fov"] = study["fov"]
    if study.get("camera") == "face":
        opts["elevation"] = 89.9
    if opts["fluorescence"] == "off":
        opts["visible-extinction"] = 0
    opts["max-depth"] = max(192, opts["max-depth"])
    return {**opts, "width": size, "height": size, "probe-nm": wavelength, "probe-grid": grid}


def paper_settings(p, study):
    if set(study) - {"profile", "width", "samples", "frames", "tilt", "axes", "star", "spread-model", "pupil-samples", "lens-mm", "lower-reference"}:
        raise ValueError("Unknown literature control.")
    if p["cut"] not in ("round", "old-european") or p["diameter"] > 25:
        raise ValueError("Use a round brilliant or Old European cut up to 25 mm.")
    if p["material"] != "diamond" or p["fluorescence"] != "off":
        raise ValueError("Select clear diamond and turn off fluorescence for the paper measurements.")
    profile = study.get("profile", "native")
    if profile not in ("native", "gia", "sasian"):
        raise ValueError("Choose a literature profile.")
    options = {k: p[k] for k in ("cut", "diameter", "table", "crown", "pavilion", "culet",
                                 "girdle", "lower-half", "seed", "threads", "yaw")}
    options["profile"] = profile
    reference = study.get("lower-reference", "center")
    if reference not in ("center", "vertex") or (profile == "native" and reference == "vertex"):
        raise ValueError("Use center, or choose a paper geometry to measure to the culet vertex.")
    if reference == "vertex" and p["lower-half"] * (1 - p["culet"]/math.cos(math.pi/8)) < .25:
        raise ValueError("The converted lower-half length is below 25%.")
    options["lower-reference"] = reference
    model = study.get("spread-model", "figure")
    if model not in ("figure", "index", "legacy"):
        raise ValueError("Unknown dispersion model.")
    options["spread-model"] = model
    options["spots"] = "on"
    pupil = study.get("pupil-samples", 0)
    lens = study.get("lens-mm", 50)
    if type(pupil) is not int or pupil not in (0, 16, 64, 128):
        raise ValueError("Choose a listed pupil sample count.")
    if type(lens) is not int or lens not in (35, 50, 85) or ("lens-mm" in study and not pupil):
        raise ValueError("Choose a listed lens and enable the aperture series.")
    if pupil:
        options.update({"pupil-samples": pupil, "lens-mm": lens})
    for key, choices in (("width", (144, 80, 96, 256, 384)), ("samples", (131072, 32768, 524288, 1048576)),
                         ("frames", (7, 1, 3, 5, 9, 15, 21)), ("axes", (1, 2))):
        value = study.get(key, choices[0])
        if type(value) is not int or value not in choices:
            raise ValueError("Invalid paper " + key)
        options[key] = value
    if options["frames"] == 1 and options["axes"] != 1:
        raise ValueError("Single-view studies need one axis.")
    if profile == "native" and "star" in study:
        raise ValueError("Native stars follow the existing cut geometry.")
    for key, lo, hi, default in (("tilt", .1, 30, 15), ("star", .2, .9, .50)):
        if key == "star" and profile == "native":
            continue
        value = study.get(key, default)
        if type(value) not in (int, float) or not lo <= value <= hi:
            raise ValueError("Invalid paper " + key)
        options[key] = value
    return options


def validate_study(phase, data):
    if phase not in STUDIES or not isinstance(data, dict) or set(data) - {"parameters", "study"}:
        raise ValueError("Expected stone parameters and study controls.")
    _, p = validate_request({"phase": "final", "parameters": data.get("parameters", {})})
    if p.pop("zoning") != "off" or p.pop("silk") != 0:
        raise ValueError("The illustrative sapphire is for Render. Switch zoning off and set silk to zero for studies.")
    study = data.get("study", {})
    if not isinstance(study, dict):
        raise ValueError("Study controls must be an object.")
    if phase == "literature":
        return phase, paper_settings(p, study)
    if phase == "maps":
        return phase, map_settings(p, study)
    bounds = {"detector-fwhm": (0, 600), "fov": (5, 120), "probe-grid": (2, 8), "probe-nm": (380, 780), "turn": (0, 180), "tilt": (0.1, 60)}
    controls = {"probe-grid": 2, "probe-nm": 550, "turn": 10, "tilt": 8}
    study = dict(study)
    bounds.update({"frames": (1, 33), "axes": (1, 2),
                   "wlr-samples": (256, 16777216), "dispersion-width": (12, 1024)})
    optics = False
    if "lights" in study:
        lights = study.pop("lights")
        rigs = lights.split(",") if isinstance(lights, str) else []
        if not rigs or len(set(rigs)) != len(rigs) or any(k not in ENUMS["light"] for k in rigs):
            raise ValueError("Choose distinct lighting rigs.")
        controls["lights"] = lights
    if phase == "analyze":
        tracking = study.pop("path-study", "off")
        if tracking not in ("off", "standard", "keep-tir"):
            raise ValueError("Choose off, standard or keep-tir for the path study.")
        if tracking != "off":
            if (p["fluorescence"] != "off" or p["birefringence"] != "off"
                    or p["dispersion-scale"] == 0):
                raise ValueError("Use a dispersive stone without fluorescence or birefringence for path influence.")
            if p["backend"] == "hip" or p["precision"] == "float" or p["device"] != "auto":
                raise ValueError("Select CPU double or automatic compute for path influence.")
            p.update(backend="cpu", precision="double")
            p["max-depth"] = 1024
            controls.update(roulette=tracking, influence="on")
        optics = study.pop("optics", False)
        if type(optics) is not bool:
            raise ValueError("Optics must be a boolean.")
        if optics:
            controls["optics"] = "on"
        bounds.update({"tolerance-angle": (0, 5), "tolerance-ratio": (0, .1)})
    choices = {"quality": SEARCH_QUALITY if phase == "optimize" else QUALITY, "camera": ("face", "current")}
    if phase == "optimize":
        bounds.update({"risk": (0, 1), "min-wlr": (0, 1), "min-dispersion": (0, 1)})
        if "limit-scope" in study:
            scope = study.pop("limit-scope")
            if scope not in ("mean", "worst"):
                raise ValueError("Use mean or worst limits.")
            controls["limit-scope"] = scope
        bounds.update({"table-span": (0, .65), "crown-span": (0, 40), "pavilion-span": (0, 35),
                       "max-depth-mm": (0, 100), "min-carat": (0, 100000), "min-return": (0, 1),
                       "culet-span": (0, .25), "lower-half-span": (0, .65),
                       "max-extinction": (0, 1), "max-window": (0, 1),
                       "max-contrast-loss": (0, 1), "steps": (3, 7), "confirm": (0, 10)})
        controls.update({"table-span": .03, "crown-span": 2, "pavilion-span": 1.5,
                         "culet-span": 0, "lower-half-span": 0, "max-extinction": 1, "max-window": 1,
                         "max-contrast-loss": 1, "steps": 3, "confirm": 3, "min-carat": 0, "max-depth-mm": 0, "min-return": 0})
        objective = study.get("objective", "balanced")
        if not isinstance(objective, str) or objective not in OBJECTIVES:
            raise ValueError("Unknown search objective.")
        study = dict(study)
        study.pop("objective", None)
        if objective == "custom":
            weights = study.pop("weights", None)
            if (not isinstance(weights, list) or len(weights) not in (10, 12, 13, 15) or
                    any(type(w) not in (int, float) or not 0 <= w <= 100 for w in weights) or
                    not any(weights)):
                raise ValueError("Use 10, 12, 13 or 15 weights from 0 to 100 with at least one positive value.")
            controls["weights"] = ",".join(str(w) for w in weights)
        else:
            controls["objective"] = objective
    for key, value in study.items():
        if key in choices:
            if not isinstance(value, str) or value not in choices[key]:
                raise ValueError(f"Invalid study {key}.")
        elif key in bounds:
            low, high = bounds[key]
            if type(value) not in (float, int) or not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}.")
            controls[key] = value
        else:
            raise ValueError(f"Unknown study parameter: {key}")
    for key in ("frames", "axes", "wlr-samples", "dispersion-width"):
        if key in controls:
            if controls[key] != int(controls[key]):
                raise ValueError(f"{key} must be an integer.")
            controls[key] = int(controls[key])
    frames = controls.get("frames", 1)
    if "influence" in controls and (frames < 3 or controls["turn"] != 0):
        raise ValueError("Path influence needs three or more frames and zero light rotation.")
    if not frames % 2 or (frames == 1 and controls.get("axes", 1) != 1):
        raise ValueError("Use 3–33 odd frames for rocking or 1 for a fixed view.")
    if frames > 1 and (study.get("camera", "face") != "face" or controls["tilt"] < .1*(frames//2)):
        raise ValueError("Rocking needs a face-up camera and steps of at least 0.1°.")
    if controls["probe-grid"] not in (2, 4, 8):
        raise ValueError("Choose 2, 4 or 8 rays per axis.")
    controls["probe-grid"] = int(controls["probe-grid"])
    quality = study.get("quality", "standard")
    width, spp = (SEARCH_QUALITY if phase == "optimize" else QUALITY)[quality]
    if phase == "optimize":
        if frames > 1 and quality == "quick":
            width = 20
        if frames == 1:
            if objective in ("robust", "motion", "multi") or (objective == "custom" and any(weights[12:13])):
                raise ValueError("Choose at least 3 frames to score motion.")
            if (controls.get("risk") or controls.get("limit-scope") == "worst") and "lights" not in controls:
                raise ValueError("Choose multiple lights or angles for risk and worst limits.")
        if controls["confirm"] and controls["probe-grid"] > 4:
            raise ValueError("Use a 2 or 4 grid when rechecking cuts.")
        needs_uv = (objective in ("glow", "lift") or controls["max-contrast-loss"] < 1 or
                    (objective == "custom" and any(weights[10:12])))
        if needs_uv and (p["fluorescence"] != "n3" or p["uv-power"] <= 0 or p["n3-absorption"] <= 0 or
                         p["quantum-yield"] <= 0 or p["quenching"] >= 1):
            raise ValueError("Glow, lift and contrast loss require active N3 emission. Check UV, uptake, yield and quenching.")
        if controls["steps"] not in (3, 5, 7) or controls["confirm"] != int(controls["confirm"]):
            raise ValueError("Choose 3, 5 or 7 steps and an integer confirmation count.")
        controls["steps"] = int(controls["steps"])
        controls["confirm"] = int(controls["confirm"])
        if not any(controls[key + "-span"] for key in SEARCH_AXES):
            raise ValueError("Select at least one nonzero search span.")
        for key in SEARCH_AXES:
            if key not in p:
                if controls[key + "-span"]:
                    raise ValueError("This cut has no adjustable lower halves.")
                continue
            low, high, _ = RANGES[key]
            span = controls[key + "-span"]
            if p[key] - span < low - 1e-12 or p[key] + span > high + 1e-12:
                raise ValueError(f"Reduce the {key} span to keep results in the viewer range {low}–{high}.")
        optics = (objective in ("multi", "wlr", "dispersion") or
                  (objective == "custom" and any(weights[13:])) or
                  controls.get("min-wlr", 0) or controls.get("min-dispersion", 0))
    if optics:
        if (p["cut"] not in ("round", "old-european") or p["material"] != "diamond" or
                p["fluorescence"] != "off" or p["dispersion-scale"] != 1 or p["diameter"] > 25 or
                study.get("camera", "face") != "face" or (frames > 1 and controls["tilt"] > 30)):
            raise ValueError("Use a face-up clear round or OEC diamond ≤25 mm, normal dispersion, no UV and tilt ≤30°.")
        if controls.get("wlr-samples", 0) % 8:
            raise ValueError("WLR samples must be a multiple of eight.")
        if controls.get("confirm") and (controls.get("wlr-samples", 0) > 4194304 or
                                        controls.get("dispersion-width", 0) > 512):
            raise ValueError("Rechecks support up to 4194304 grid samples and 512 px maps.")
    elif "wlr-samples" in controls or "dispersion-width" in controls:
        raise ValueError("Enable optical measurement or an optical objective or limit.")
    if study.get("camera", "face") == "face":
        p["elevation"] = 89.9
    p.update(width=width, height=width, spp=spp, mode="beauty")
    p["max-depth"] = max(192, p["max-depth"])
    return phase, {**p, **controls}


def study_command(binary, phase, parameters, output):
    # Called only with the allowlisted output of validate_study.
    if phase not in STUDIES:
        raise ValueError("Unknown study.")
    command = [str(binary), phase]
    if phase == "optimize":
        command.extend(("--previews", "on"))
    for key, value in parameters.items():
        command.extend(("--" + key, str(value)))
    return command + ["--output", str(output)]


def render_command(binary, parameters, output):
    """Build only renderer arguments, after request validation strips viewer controls."""
    unknown = set(parameters) - set(DEFAULTS)
    if unknown:
        raise ValueError("Not a renderer parameter: " + sorted(unknown)[0])
    command = [str(binary), "render"]
    for key, value in parameters.items():
        if key in ("zoning", "silk") and value == DEFAULTS[key]:
            continue
        command += ["--" + key, str(value)]
    return command + ["--output", str(output)]


def terminate_process(process):
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=1.0)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2.0)
    except (ProcessLookupError, OSError):
        pass


class RenderManager:
    def __init__(self, binary: Path, directory: Path):
        self.binary = binary
        self.directory = directory
        self.lock = threading.Lock()
        self.process = None
        self.job = 0
        self.studies = {}
        self.image = None
        self.metadata = None
        self.state = {"id": 0, "state": "idle", "phase": "preview", "progress": 0,
                      "message": "Ready", "elapsed": 0, "image_id": 0}

    def start(self, phase, parameters):
        with self.lock:
            self.job += 1
            job = self.job
            previous = self.process
            self.process = None
            self.state = {
                "id": job, "state": "rendering", "phase": phase,
                "progress": 0, "message": "Starting renderer", "started": time.monotonic(),
                "image_id": self.state.get("image_id", 0), "parameters": parameters,
            }
        thread = threading.Thread(target=self._run, args=(job, phase, parameters, previous), daemon=True)
        thread.start()
        return job

    def _run(self, job, phase, parameters, previous):
        terminate_process(previous)
        study = phase in STUDIES
        output = self.directory / (f"study-{job}.json" if study else f"render-{job}.png")
        process = None
        try:
            command = (study_command(self.binary, phase, parameters, output) if study
                       else render_command(self.binary, parameters, output))
            with self.lock:
                if job != self.job:
                    return
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                           text=True, errors="replace", bufsize=1, cwd=ROOT)
                self.process = process
                self.state["message"] = {"analyze": "Measuring cut", "optimize": "Searching cuts", "maps": "Tracing maps", "literature": "Tracing reference metrics"}.get(phase, "Tracing spectral rays")
            lines = []
            for line in process.stdout:
                lines.append(line.rstrip())
                lines = lines[-40:]
                match = re.search(r"progress\s*[=:]\s*([\d.]+)", line, re.IGNORECASE)
                with self.lock:
                    if job != self.job:
                        break
                    if match:
                        self.state["progress"] = max(0, min(99, float(match.group(1))))
            return_code = process.wait()
            with self.lock:
                if job != self.job:
                    return
                self.process = None
                self.state["elapsed"] = time.monotonic() - self.state["started"]
                if return_code != 0 or not output.is_file():
                    self.state.update(state="error", message="Render failed", log="\n".join(lines)[-4000:])
                    return
                if study:
                    report = json.loads(output.read_text(encoding="utf-8"))
                    expected = phase if phase in ("maps", "literature") else "performance"
                    if report.get("version") != VERSION or expected not in report:
                        raise ValueError("Rebuild the renderer to match this viewer.")
                    files = {"report.json": output}
                    if phase == "literature":
                        data = report["literature"]
                        if report.get("method") != "all" or len(data["sasian2007"]) != parameters["frames"] * parameters["axes"]:
                            raise ValueError("Incomplete literature study.")
                        if data.get("lower_reference", "center") != parameters["lower-reference"]:
                            raise ValueError("Unexpected lower-half reference.")
                        if data.get("spread_model") != parameters["spread-model"]:
                            raise ValueError("Unexpected dispersion model.")
                        files["spots.csv"] = output.with_name(output.stem + "-spots.csv")
                        if "aperture" in data:
                            for stop in data["aperture"]["stops"]:
                                files[f"f{stop}.png"] = output.with_name(f"{output.stem}-f{stop}.png")
                        files["vfi.png"] = output.with_name(output.stem + "-vfi.png")
                        files["views.csv"] = output.with_suffix(".csv")
                        with files["views.csv"].open("w", newline="", encoding="utf-8") as stream:
                            for index, row in enumerate(data["sasian2007"]):
                                values = {"index": index, "wlr": data["gia1998"]["wlr"],
                                          "lower_reference": data.get("lower_reference", "center"),
                                          "lower_input": data.get("lower_input", report["geometry"]["lower_half"]),
                                          "lower_effective": report["geometry"]["lower_half"],
                                          "dclr_proxy": data["gia2001"]["dclr_proxy"],
                                          "legacy_proxy": data["gia2001"]["legacy_proxy"],
                                          "spread_model": data["spread_model"], "scale": data["scale"]}
                                for k, val in row.items():
                                    if isinstance(val, list):
                                        values.update({f"{k}_{i}": x for i, x in enumerate(val)})
                                    else:
                                        values[k] = val
                                if not index:
                                    writer = csv.DictWriter(stream, fieldnames=list(values))
                                    writer.writeheader()
                                writer.writerow(values)
                                for layer in ("aset", "forward", "reverse", "rings", "sectors"):
                                    filename = f"paper-{index}-{layer}.png"
                                    files[filename] = output.with_name(output.stem + "-" + filename)
                    if phase == "maps":
                        for name in ("return", "window", "pride", "aset"):
                            files[name + ".png"] = output.with_name(output.stem + "-" + name + ".png")
                    if phase == "optimize":
                        files["candidates.csv"] = output.with_suffix(".csv")
                        write_candidates(files["candidates.csv"], report["optimization"])
                        for row in report["optimization"]["candidates"]:
                            for key, stage in (("metrics", "grid"), ("confirmation", "check")):
                                if key not in row:
                                    continue
                                suffixes = ["", "-window", "-return"]
                                if "fluorescence" in row[key]:
                                    suffixes.extend(("-uv-off", "-emission"))
                                for suffix in suffixes:
                                    filename = f"{stage}-{row['id']}{suffix}.png"
                                    files[filename] = output.with_name(output.stem + "-" + filename)
                    if phase == "analyze":
                        files["diagram.svg"] = output.with_suffix(".svg")
                        files["stone.obj"] = output.with_suffix(".obj")
                        files["facets.csv"] = output.with_name(output.stem + "-facets.csv")
                        panes = report["performance"].get("rocking", {}).get("panes", [])
                        if panes:
                            files["panes.csv"] = output.with_name(output.stem + "-panes.csv")
                            with files["panes.csv"].open("w", newline="", encoding="utf-8") as stream:
                                columns = list(dict.fromkeys(k for pane in panes for k in pane))
                                writer = csv.DictWriter(stream, fieldnames=["index", *columns])
                                writer.writeheader()
                                for index, pane in enumerate(panes):
                                    writer.writerow({"index": index, **pane})
                                    for suffix in ("", "-change"):
                                        name = f"pane-{index}{suffix}.png"
                                        files[name] = output.with_name(output.stem + "-" + name)
                        if parameters["fluorescence"] == "n3":
                            for name in ("uv-off", "emission"):
                                files[name + ".png"] = output.with_name(output.stem + "-" + name + ".png")
                        for key, suffix in (("beauty", ""), ("window", "-window"), ("return", "-return")):
                            files[key + ".png"] = output.with_name(output.stem + suffix + ".png")
                    if not all(path.is_file() for path in files.values()):
                        raise ValueError("Incomplete analysis outputs.")
                    old = self.studies.get(phase)
                    self.studies[phase] = (job, files)
                    self.state.update(state="ready", progress=100, study_id=job,
                                      message="Study ready")
                    if old:
                        for path in old[1].values():
                            path.unlink(missing_ok=True)
                    return
                # Keep one display image and its data file. Files from cancelled jobs are cleaned below.
                self.image = output
                self.metadata = output.with_suffix(".json")
                self.state.update(state="ready", progress=100, image_id=job,
                                  message="Preview ready" if phase == "preview" else "Final render ready")
                if self.metadata.is_file():
                    try:
                        self.state["stats"] = json.loads(self.metadata.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        pass
            self._clean_old_files(job)
        except Exception as exc:
            with self.lock:
                if job == self.job:
                    self.process = None
                    self.state.update(state="error", message=str(exc),
                                      elapsed=time.monotonic() - self.state["started"])
        finally:
            if process is not None:
                terminate_process(process)
                if process.stdout:
                    process.stdout.close()

            if study:
                with self.lock:
                    saved = self.studies.get(phase)
                    if not saved or saved[0] != job:
                        for path in self.directory.glob(f"study-{job}[.-]*"):
                            path.unlink(missing_ok=True)

    def study_file(self, job, filename):
        with self.lock:
            for current, files in self.studies.values():
                if job == current and filename in files:
                    return files[filename].read_bytes()
        return None

    def _clean_old_files(self, finished_job):
        # A newer job may already be writing. Only remove strictly older outputs.
        for path in self.directory.glob("render-*"):
            match = re.match(r"render-(\d+)\.", path.name)
            if match and int(match.group(1)) < finished_job:
                try:
                    path.unlink()
                except OSError:
                    pass

    def snapshot(self):
        with self.lock:
            result = dict(self.state)
            if result["state"] == "rendering":
                result["elapsed"] = time.monotonic() - result["started"]
            result.pop("started", None)
            return result

    def bytes_for(self, metadata=False):
        with self.lock:
            path = self.metadata if metadata else self.image
            if path and path.is_file():
                return path.read_bytes()
        return None

    def cancel(self):
        with self.lock:
            self.job += 1
            process, self.process = self.process, None
            self.state.update(id=self.job, state="cancelled", message="Render stopped")
            if "started" in self.state:
                self.state["elapsed"] = time.monotonic() - self.state["started"]
        threading.Thread(target=terminate_process, args=(process,), daemon=True).start()

    def close(self):
        with self.lock:
            self.job += 1
            process, self.process = self.process, None
        terminate_process(process)


class ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Status polling should not flood a user's terminal.
        if args and str(args[0]).startswith("POST"):
            sys.stdout.write("viewer: " + format % args + "\n")

    def _send(self, status, body, content_type="application/json; charset=utf-8", attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if attachment:
            self.send_header("Content-Disposition", 'attachment; filename="' + attachment + '"')
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status, value):
        self._send(status, json.dumps(value, allow_nan=False).encode("utf-8"))

    def _local_request(self):
        host = self.headers.get("Host", "")
        port = self.server.server_port
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self._local_request():
            self._json(403, {"error": "Use the local viewer address."})
            return
        path = urlsplit(self.path).path
        if path == "/":
            document = HTML.read_text(encoding="utf-8").replace("__GEMTRACE_TOKEN__", self.server.token)
            self._send(200, document.encode("utf-8"), "text/html; charset=utf-8")
        elif path in ("/scintillation", "/api/scintillation-results"):
            try:
                result = scintillation_view.current(getattr(self.server, "scintillation_root", None))
                if path == "/scintillation":
                    self._send(200, scintillation_view.document(result, live=True).encode(), "text/html; charset=utf-8")
                else:
                    self._json(200, result)
            except (OSError, ValueError, KeyError, TypeError):
                self._json(400, {"error": "Cannot read the selected scintillation study."})
        elif path in ("/films", "/api/films") or path.startswith("/films/"):
            film_view.serve(self, path)
        elif path in ("/paired", "/api/paired-results"):
            try:
                sample = parse_qs(urlsplit(self.path).query).get("sample", [None])[0]
                result = paired_view.current(getattr(self.server, "paired_root", None), sample)
                if path == "/paired":
                    self._send(200, paired_view.document(result, live=True).encode(), "text/html; charset=utf-8")
                else:
                    self._json(200, result)
            except (OSError, ValueError, KeyError, TypeError):
                self._json(400, {"error": "Cannot read the selected paired study."})
        elif path in ("/focus", "/api/focus-results"):
            try:
                sample = parse_qs(urlsplit(self.path).query).get("sample", [None])[0]
                result = focus_view.current(getattr(self.server, "focus_root", None), sample)
                if path == "/focus":
                    self._send(200, focus_view.document(result, live=True).encode(), "text/html; charset=utf-8")
                else:
                    self._json(200, result)
            except (OSError, ValueError, KeyError, TypeError):
                self._json(400, {"error": "Cannot read the selected focus study."})
        elif path in ("/validation", "/api/validation-results"):
            try:
                sample = parse_qs(urlsplit(self.path).query).get("sample", [None])[0]
                result = validation_view.current(getattr(self.server, "validation_root", None), sample)
                if path == "/validation":
                    self._send(200, validation_view.document(result, live=True).encode(), "text/html; charset=utf-8")
                else:
                    self._json(200, result)
            except (OSError, ValueError, KeyError, TypeError):
                self._json(400, {"error": "Cannot read the selected validation study."})
        elif path in ("/certification", "/api/certification-results"):
            try:
                sample = parse_qs(urlsplit(self.path).query).get("sample", [None])[0]
                result = certification_view.current(getattr(self.server, "certification_root", None), sample)
                if path == "/certification":
                    self._send(200, certification_view.document(result, live=True).encode(), "text/html; charset=utf-8")
                else:
                    self._json(200, result)
            except (OSError, ValueError, KeyError, TypeError):
                self._json(400, {"error": "Cannot read the selected certification study."})
        elif path in ("/robustness", "/api/robustness-results"):
            try:
                result = robustness_view.current(getattr(self.server, "robustness_root", None))
                if path == "/robustness":
                    self._send(200, robustness_view.document(result, live=True).encode(), "text/html; charset=utf-8")
                else:
                    self._json(200, result)
            except (OSError, ValueError, KeyError, TypeError):
                self._json(400, {"error": "Cannot read the selected robustness study."})
        elif path in ("/stability", "/api/stability-results"):
            try:
                result = stability_view.current(getattr(self.server, "stability_root", None))
                if path == "/stability":
                    self._send(200, stability_view.document(result, live=True).encode(), "text/html; charset=utf-8")
                else:
                    self._json(200, result)
            except (OSError, ValueError, KeyError, TypeError):
                self._json(400, {"error": "Cannot read the selected stability study."})
        elif path in ("/fire-lab","/api/fire-results"):
            try:
                result = fire_view.current(getattr(self.server,"fire_root",None))
                if path == "/fire-lab":
                    self._send(200,fire_view.document(result,self.server.token).encode(),"text/html; charset=utf-8")
                else:
                    self._json(200,result)
            except (OSError,ValueError,KeyError,TypeError):
                self._json(400,{"error":"Cannot read the selected Fire lab results directory."})
        elif path == "/decisions":
            self._send(200, decision_view.document(local=True).encode(), "text/html; charset=utf-8")
        elif path == "/refinement":
            self._send(200, refinement_view.document(token=self.server.token).encode(), "text/html; charset=utf-8")
        elif path == "/convergence":
            self._send(200, dashboard.document(token=self.server.token).encode(), "text/html; charset=utf-8")
        elif path == "/research":
            self._send(200, research.document().encode(), "text/html; charset=utf-8")
        elif path == "/experiments":
            self._send(200, camera.document(token=self.server.token).encode(), "text/html; charset=utf-8")
        elif path == "/api/config":
            self._json(200, {"version": VERSION, "defaults": {**DEFAULTS, **VIEWER_DEFAULTS},
                             "options": {**ENUMS, "preview-spp": PREVIEW_SAMPLES},
                             "cut_defaults": CUT_DEFAULTS, "uniaxial_materials": UNIAXIAL_MATERIALS,
                             "paired_spectra": {name: {"source": spec[0], "knots": pleochroism.pairs(name)}
                                                for name, spec in pleochroism.PROFILES.items()},
                             "startup": getattr(self.server, "starting_view", {}),
                             "paper_stones": paper_stones(), "compute": self.server.capabilities})
        elif path == "/api/status":
            self._json(200, self.server.manager.snapshot())
        elif match := re.fullmatch(
            r"/study/([0-9]{1,12})/(report[.]json|(?:beauty|return|window|uv-off|emission|pride|aset)[.]png|"
            r"paper-[0-9]{1,2}-(?:aset|forward|reverse|rings|sectors)[.]png|vfi[.]png|f[1-4]0[.]png|"
            r"(?:facets|panes|candidates|views|spots)[.]csv|diagram[.]svg|stone[.]obj|pane-[0-9]{1,3}(?:-change)?[.]png|"
            r"(?:grid|check)-[0-9]{1,5}(?:-window|-return|-uv-off|-emission)?[.]png)", path
        ):
            filename = match.group(2)
            content = self.server.manager.study_file(int(match.group(1)), filename)
            if content is None:
                self._json(404, {"error": "Study unavailable. Run it again."})
            elif filename.endswith(".csv"):
                self._send(200, content, "text/csv; charset=utf-8", "GemTrace-" + filename)
            elif filename in ("diagram.svg", "stone.obj"):
                mime = "image/svg+xml" if filename.endswith(".svg") else "model/obj"
                self._send(200, content, mime, "GemTrace-" + filename)
            elif filename == "report.json":
                self._send(200, content, "application/json", "GemTrace-study.json")
            else:
                self._send(200, content, "image/png")
        elif path in ("/image.png", "/download.png", "/metadata.json"):
            metadata = path == "/metadata.json"
            content = self.server.manager.bytes_for(metadata)
            if content is None:
                self._json(404, {"error": "No completed render yet."})
            else:
                extension = ".json" if metadata else ".png"
                attachment = "GemTrace-render" + extension if path != "/image.png" else None
                self._send(200, content, "application/json" if metadata else "image/png", attachment)
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self):
        if not self._local_request() or self.headers.get("X-GemTrace-Token") != self.server.token:
            self._json(403, {"error": "Refresh the local viewer and try again."})
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            self._json(415, {"error": "Expected JSON."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 16384:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(size))
            path = urlsplit(self.path).path
            if path == "/api/fire-lab":
                self._json(200, fire_view.live(self.server.manager.binary, data))
            elif path == "/api/refinement":
                self._json(200, refinement_view.live(self.server.manager.binary, data))
            elif path == "/api/convergence":
                self._json(200, dashboard.live(self.server.manager.binary, data))
            elif path == "/api/camera":
                self._json(200, camera.live(self.server.manager.binary, data))
            elif path == "/api/render":
                phase, parameters = validate_request(data)
                job = self.server.manager.start(phase, parameters)
                self._json(202, {"id": job, "phase": phase})
            elif path in ("/api/" + name for name in STUDIES):
                phase, parameters = validate_study(path[5:], data)
                job = self.server.manager.start(phase, parameters)
                self._json(202, {"id": job, "phase": phase})
            elif path == "/api/cancel":
                self.server.manager.cancel()
                self._json(200, {"state": "cancelled"})
            else:
                self._json(404, {"error": "Not found."})
        except (ValueError, TypeError, OverflowError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})


def find_binary(requested):
    if requested:
        candidate = Path(requested).expanduser().resolve()
        if not candidate.is_file():
            raise ValueError(f"Renderer not found: {candidate}")
        return candidate
    candidates = [ROOT / "build-hip" / "gemtrace", ROOT / "build" / "gemtrace", ROOT / "build" / "gemtrace.exe",
                  ROOT / "build" / "Release" / "gemtrace.exe", ROOT / "gemtrace"]
    failures = []
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            check = subprocess.run([str(candidate), "--version"], capture_output=True,
                                   timeout=8, check=True, text=True)
            if check.stdout.strip() == "GemTrace " + VERSION:
                for message in failures:
                    print("Skipped " + message, file=sys.stderr)
                return candidate.resolve()
            detail = check.stdout.strip()[:80]
        except (OSError, subprocess.SubprocessError) as exc:
            detail = str(exc)
        failures.append(f"{candidate} ({detail})")
    if failures:
        raise ValueError(f"Need GemTrace v{VERSION}. Rebuild with make or make hip. Found " + ", ".join(failures))
    raise ValueError("Build GemTrace first, or pass --binary /path/to/gemtrace.")


def read_capabilities(binary):
    """Read the renderer's own discovery report; never infer a GPU from its name."""
    fallback = {"cpu_available": True, "hip_compiled": False, "devices": [],
                "hip_runtime_error": ""}
    try:
        with tempfile.TemporaryDirectory(prefix="gemtrace-devices-") as directory:
            output = Path(directory) / "devices.json"
            result = subprocess.run([str(binary), "devices", "--output", str(output)],
                                    cwd=ROOT, text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, timeout=10, check=False)
            if result.returncode:
                raise ValueError((result.stderr or result.stdout).strip()[-1000:] or "Device discovery failed.")
            report = json.loads(output.read_text(encoding="utf-8"))
            if not isinstance(report, dict) or not isinstance(report.get("devices"), list):
                raise ValueError("Invalid device discovery report.")
            return report
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        fallback["hip_runtime_error"] = str(exc)
        return fallback


# The original six glow experiments are now native viewer starting points.
# Only fields that differ from the normal controls are assigned.
GLOW_SCENES = {
    "eclipse": dict(cut="old-european", light="soft-window", culet=.12, yaw=25, elevation=89,
                    uv_power=.30, visible_scale=.24, quantum_yield=.8, exposure=.7,
                    light_fill=.05, light_size=1.1, light_rotation=20),
    "sparks": dict(cut="old-european", light="stripboxes", culet=.12, yaw=0, elevation=89,
                   uv_power=.24, visible_scale=.30, quantum_yield=.8, exposure=.7,
                   light_fill=.05, light_size=1.1, light_rotation=20),
    "blacklight": dict(cut="trillion", light="studio", yaw=20, elevation=70,
                       uv_power=.75, visible_scale=0, quantum_yield=.7, exposure=.5),
    "honey": dict(cut="radiant", material="yellow-diamond", absorption_scale=.15,
                  light="soft-window", yaw=18, elevation=84, uv_power=.23, visible_scale=.5,
                  quantum_yield=.7, exposure=.9, light_fill=.6, light_size=1.2, light_rotation=40),
    "steps": dict(cut="asscher", light="studio", yaw=13, elevation=78, uv_power=.25,
                  visible_scale=.6, quantum_yield=.75, exposure=1.3, light_fill=.2,
                  light_size=1.4, light_rotation=32, source_polarizer="0", analyzer="90"),
    "halo": dict(cut="round", light="dark-field", yaw=0, elevation=89,
                 uv_power=.30, visible_scale=.45, quantum_yield=.8, exposure=.4,
                 light_fill=0, light_size=1.25),
}
OEC_PRESETS = ("multi-oec", "multi-round", "multi-oec-view", "multi-round-view",
               "multi-oec-local", "multi-round-local", "rock-oec", "rock-round", "rock-oec-view", "rock-round-view", "rock-oec-local", "rock-round-local", "oec-fire", "oec-refine", "oec-finalist", "oec-open", "n2-5375", "p008", "oec-steep")
PAPER_PRESETS = ("paper-gia", "paper-sasian", "paper-rd01", "paper-aperture", "paper-oec", "paper-round")
START_PRESETS = ("trans-sapphire", *pleochroism.PROFILES, "films", "paired", "focus", "validation", "certification", "scintillation", "robustness", "stability", "fire-lab", "decisions", "refinement", "convergence", "research", "experiments", "tungsten-6h", *PAPER_PRESETS, *OEC_PRESETS, "pride", "pride-side", "glow", "lift", *GLOW_SCENES)


def starting_view(name, compare=False):
    if name == "trans-sapphire":
        return {"preset": name, "values": {
            "material": "pink-sapphire", "cut": "emerald", "diameter": 6.5,
            "ratio": 1.35, "corner": .15, "table": .69, "crown": 31, "pavilion": 44,
            "birefringence": "uniaxial", "pleochroism": "auto", "polarization": "on",
            "optic-axis-yaw": 0, "optic-axis-elevation": 90, "analyzer": "none",
            "zoning": "trans", "silk": .24, "absorption-scale": 1.35,
            "backend": "cpu", "precision": "double", "max-depth": 256,
            "light": "studio", "illuminant": "blackbody", "temperature": 6050,
            "background": "backlit", "light-rotation": 126, "light-size": .80, "light-fill": 1.15,
            "yaw": 0, "elevation": 88, "exposure": 1.4, "seed": 42,
            "resolution": 512, "spp": 256, "preview-spp": 24,
        }}
    if name in pleochroism.PROFILES:
        return {"preset": name, "values": {
            "material": name, "cut": "round", "diameter": 1.0 if name == "tourmaline" else 6.5,
            "birefringence": "uniaxial", "pleochroism": "auto", "polarization": "on",
            "optic-axis-yaw": 90, "optic-axis-elevation": 0, "analyzer": "0",
            "backend": "cpu", "precision": "double", "max-depth": 256,
            "light": "light-tent", "illuminant": "d65", "background": "dark",
            "yaw": 0, "elevation": 89, "exposure": 0.2, "seed": 42,
            "resolution": 512, "spp": 256, "preview-spp": 24,
        }}
    if name == "tungsten-6h":
        return {"preset": name, "values": {
            "cut": "round", "material": "moissanite-6h", "birefringence": "uniaxial",
            "backend": "cpu", "precision": "double", "polarization": "on", "max-depth": 256,
            "illuminant": "a", "light": "soft-window", "background": "dark", "elevation": 24,
            "yaw": 25, "exposure": -3.2, "resolution": 512, "spp": 512, "seed": 271,
        }}
    if name in ("films", "paired", "focus", "validation", "certification", "scintillation", "robustness", "stability", "fire-lab", "decisions", "refinement", "convergence", "research", "experiments"):
        return {"preset": name}
    if not name or name in PAPER_PRESETS or name in OEC_PRESETS or name in ("pride", "pride-side"):
        return {"preset": name}
    values = dict(GLOW_SCENES["eclipse" if name in ("glow", "lift") else name])
    if name in ("glow", "lift"):
        values["visible_scale"] = .45
    params = {**CUT_DEFAULTS[values["cut"]], "background": "dark", "fluorescence": "n3",
              **{k.replace("_", "-"): value for k, value in values.items()}}
    validate_request({"phase": "final", "parameters": params})
    return {"preset": name, "values": params, "compare": compare}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", help="Path to the compiled GemTrace executable")
    parser.add_argument("--port", type=int, default=8765, help="Local HTTP port (default: 8765; 0 chooses a free port)")
    parser.add_argument("--preset", choices=START_PRESETS,
                        help="Open trans-sapphire with colour zoning and rutile silk, pink-sapphire or tourmaline pleochroism, the steeper N2 challenger, paired studies, focused studies, P008, optical validation, certification and scintillation studies, N2 with 53.75%% lower halves, robustness studies, stability studies, Fire lab optical sampling, decision experiments, spatial, angular and spectral refinement, sampling uncertainty, the research report, a four-objective search, paper benchmark, rocking or fixed cut study, pride map, fluorescence search or glow experiment")
    parser.add_argument("--compare", action="store_true",
                        help="Start a glow experiment with the three UV views in Measure")
    parser.add_argument("--stability-results", type=Path, help="Read a stability run without owning its worker")
    parser.add_argument("--film-results", type=Path, help="Movie directory for --preset films (default results/film60)")
    parser.add_argument("--paired-results", type=Path, default=os.getenv("GEMTRACE_PAIRED_DIR") or None,
                        help="Read a v0.29 paired run without owning its worker")
    parser.add_argument("--focus-results", type=Path, default=os.getenv("GEMTRACE_FOCUS_DIR") or None,
                        help="Read a v0.28 focus run without owning its worker")
    parser.add_argument("--validation-results", type=Path, default=os.getenv("GEMTRACE_VALIDATION_DIR") or None,
                        help="Read a v0.27 work validation run (default GEMTRACE_VALIDATION_DIR)")
    parser.add_argument("--scintillation-results", type=Path, default=os.getenv("GEMTRACE_SCINTILLATION_DIR") or None,
                        help="Read an independent scintillation sweep (default GEMTRACE_SCINTILLATION_DIR)")
    parser.add_argument("--certification-results", type=Path, default=os.getenv("GEMTRACE_CERTIFICATION_DIR") or None,
                        help="Read a certification run without owning its worker (default GEMTRACE_CERTIFICATION_DIR)")
    parser.add_argument("--robustness-results", type=Path, help="Read a robustness run without owning its worker")
    parser.add_argument("--fire-results", type=Path, help="Fire lab run directory for the local report")
    parser.add_argument("--no-browser", action="store_true", help="Print the URL without opening a browser")
    args = parser.parse_args()
    if args.compare and args.preset not in GLOW_SCENES:
        parser.error("--compare needs a glow experiment such as --preset eclipse")
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535.")
    try:
        binary = find_binary(args.binary)
    except ValueError as exc:
        parser.error(str(exc))
    with tempfile.TemporaryDirectory(prefix="gemtrace-viewer-") as directory:
        manager = RenderManager(binary, Path(directory))
        try:
            server = ViewerServer(("127.0.0.1", args.port), Handler)
        except OSError as exc:
            parser.error(f"Could not start viewer: {exc}; try another --port.")
        server.starting_view = starting_view(args.preset, args.compare)
        server.manager = manager
        server.stability_root = args.stability_results.resolve() if args.stability_results else None
        server.film_root = args.film_results.resolve() if args.film_results else None
        server.paired_root = args.paired_results.resolve() if args.paired_results else None
        server.focus_root = args.focus_results.resolve() if args.focus_results else None
        server.validation_root = args.validation_results.resolve() if args.validation_results else None
        server.scintillation_root = args.scintillation_results.resolve() if args.scintillation_results else None
        server.certification_root = args.certification_results.resolve() if args.certification_results else None
        server.robustness_root = args.robustness_results.resolve() if args.robustness_results else None
        server.fire_root = args.fire_results.resolve() if args.fire_results else None
        server.token = secrets.token_urlsafe(24)
        server.capabilities = read_capabilities(binary)
        version = server.capabilities.get("version")
        if version and version != VERSION:
            server.server_close()
            parser.error(f"Selected {binary} is v{version}. Rebuild it for v{VERSION} or use --binary to select a matching build.")
        if args.preset == "trans-sapphire" and not server.capabilities.get("sapphire_art"):
            server.server_close()
            parser.error(f"Selected {binary} lacks the trans-sapphire preset. Rebuild with make and use --binary build/gemtrace.")
        url = f"http://127.0.0.1:{server.server_port}/"
        if args.preset in ("films", "paired", "focus", "validation", "certification", "scintillation", "robustness", "stability", "fire-lab", "decisions", "refinement", "convergence", "research", "experiments"):
            url += args.preset
        print(f"GemTrace {VERSION} viewer: {url}\nRenderer: {binary}\nPress Ctrl+C to stop.", flush=True)
        if not args.no_browser:
            threading.Timer(0.3, lambda: webbrowser.open(url)).start()
        try:
            server.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            print("\nStopping viewer.")
        finally:
            manager.close()
            server.server_close()


if __name__ == "__main__":
    main()
