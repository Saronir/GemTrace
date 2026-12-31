"""Live viewer and portable report. No scientific packages needed to view a result."""

import json
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

from ..engine import check
from .capture import launch, validate
from .protocol import (
    CONTROLS,
    DEFAULT_OUT,
    LIGHTS,
    ROOT,
    encode,
    scene_flags,
)

lock = threading.Lock()
HERE = Path(__file__).resolve().parent


def document(data, token=""):
    return (
        (HERE / "report.html")
        .read_text(encoding="utf8")
        .replace("__TOKEN__", json.dumps(token))
        .replace("__RESULTS__", encode(data).replace("<", r"\u003c"))
    )


def bundled():
    folder = ROOT / "tools" / "reference"
    data = json.loads((folder / "firelab.json").read_text(encoding="utf8"))
    data["example"] = True
    data["extras"] = json.loads(
        (folder / "firelab-checks.json").read_text(encoding="utf8")
    )
    return data


def current(root=None):
    path = root or ROOT / DEFAULT_OUT
    if (path / "summary.json").exists():
        data = json.loads((path / "summary.json").read_text(encoding="utf8"))
        check(
            data["protocol"]["schema"] == "firelab-1",
            "Expected a Fire lab results directory",
        )
    elif root or (path / "manifest.json").exists():
        data = {
            "status": "waiting",
            "protocol": {"profile": "pending", "specimens": {"control": CONTROLS}},
        }
    else:
        data = bundled()
    if (path / "progress.json").is_file():
        data["progress"] = json.loads(
            (path / "progress.json").read_text(encoding="utf8")
        )
    return data


def live(binary, params):
    keys = {
        "family",
        "geometry",
        "light",
        "spp",
        "pixel",
        "wave",
        "packet",
        "seed",
        "box-width",
        "box-height",
        "box-balance",
        "light-fill",
        "light-softness",
        "observer",
        "lower",
    }
    check(
        isinstance(params, dict) and params.keys() == keys,
        "Expected one Fire lab preview",
    )
    f, g = params["family"], params["geometry"]
    check(
        f in ("oec", "round") and params["light"] in LIGHTS,
        "Choose a diamond and panel rig",
    )

    def number(x, lo, hi):
        check(type(x) in (int, float) and lo <= x <= hi, "Value outside preview range")
        return x

    check(type(g) is list and len(g) == 6, "Expected six dimensions")
    for v, (low, high) in zip(
        g, [(0.25, 0.85), (10, 55), (25, 55), (0, 0.15), (0.25, 0.9), (0.005, 0.15)]
    ):
        number(v, low, high)
    for k in ("spp", "packet", "seed"):
        check(type(params[k]) is int, "An integer is required")
    k, n = params["packet"], params["spp"]
    check(
        k in (1, 2, 4, 8, 16, 32) and n in (32, 64, 128, 256),
        "Use one of the offered budgets",
    )
    check(
        params["pixel"] in ("iid", "sobol", "stratified")
        and params["wave"] in ("iid", "packet", "jittered"),
        "Unknown sampling design",
    )
    args = {
        q: number(params[q], 0.25, 4)
        for q in ("box-width", "box-height", "box-balance")
    }
    args["observer"] = number(params["observer"], 0, 60)
    args["light-fill"] = number(params["light-fill"], 0, 4)
    if params["light-softness"] != "auto":
        args["light-softness"] = number(params["light-softness"], 0, 1)
    stream = ("live", number(params["seed"], 0, 2**31 - 1))
    alter = [*g[:4], number(params["lower"], 0.25, 0.90), g[5]]
    base = scene_flags(f, g, params["light"], 48, n, stream)
    alt = scene_flags(
        f,
        alter,
        params["light"],
        48,
        n,
        stream,
        panel=args,
        packet=k,
        pixel=params["pixel"],
        wave=params["wave"],
    )

    def trace(x):
        obj = launch(binary, x, preview=True)
        poses = validate(x, obj["report"])
        values = [p["fire"] for p in poses]
        r = obj["report"]["render"]
        return {
            "fire": 0.75 * mean(values) + 0.25 * min(values),
            "poses": values,
            "power": r["panel_integral"],
            "camera": n // x["packet-size"],
            "paths": obj["report"]["performance"]["paths"],
            "png": obj["png"],
            "panels": r["panels"],
            "seconds": obj["seconds"],
        }

    check(lock.acquire(False), "Another Fire lab comparison is running")
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            a, b = executor.map(trace, [base, alt])
        check(abs(a["power"] - b["power"]) < 1e-9, "Panel power changed")
        return {"base": a, "selected": b}
    except (OSError, subprocess.SubprocessError, KeyError) as exc:
        raise ValueError(
            "Preview could not finish. Check the selected renderer."
        ) from exc
    finally:
        lock.release()
