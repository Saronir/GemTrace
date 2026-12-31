"""Paired scene simulation, checked restart files and auditable per-view data."""

import hashlib
import json
import math
import subprocess
import tempfile
from pathlib import Path
from statistics import mean

from .design import NAMES, manufacture, utility

VERSION = "0.29.0"


# Archive lineage for CPU scene reports whose numeric layout has stayed compatible.
def supported(version, first=15):
    return version in {f"0.{n}.0" for n in range(first, int(VERSION.split(".")[1]) + 1)}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as stream:
        stream.write(text)
    Path(stream.name).replace(path)


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def arguments(family, geometry, spec, scene):
    width, spp, wlr, side, grid = spec
    values = manufacture(geometry, scene)
    flags = {
        "cut": "old-european" if family == "oec" else "round",
        "material": "diamond",
        "diameter": 6.5,
        **dict(zip(NAMES, values, strict=True)),
        "elevation": 89.9,
        "yaw": scene["yaw"],
        "frames": 3,
        "axes": 1,
        "tilt": 8,
        "turn": 0,
        "light": scene["light"],
        "light-rotation": scene["rotation"],
        "observer": scene["observer"],
        "observer-opacity": 0.75,
        "background": "dark",
        "backend": "cpu",
        "precision": "double",
        "polarization": "on",
        "threads": 1,
        "max-depth": 1024,
        "width": width,
        "spp": spp,
        "probe-grid": grid,
        "optics": "on",
        "wlr-samples": wlr,
        "dispersion-width": side,
        "seed": scene["seed"],
    }
    return flags


def summarize(d, flags, expected_version=VERSION):
    m = d["performance"]
    r, o, c = d["render"], m["optics"], m["rocking"]
    panes, views = c["panes"], o["views"]
    check(
        d["version"] == expected_version and d["cut"] == flags["cut"] and d["material"] == "diamond",
        "Wrong renderer or cut",
    )
    check(d["geometry"]["watertight"] and d["geometry"]["convex"], "Invalid cut")
    cp = d["cut_parameters"]
    for k, col in zip(
        NAMES,
        [
            "table_ratio",
            "crown_angle_deg",
            "pavilion_angle_deg",
            "culet_ratio",
            "lower_half_ratio",
            "girdle_ratio",
        ],
    ):
        check(math.isclose(cp[col], flags[k], abs_tol=1e-12), f"Wrong {k}")
    check(
        all(r[k] == flags[k] for k in ("seed", "width", "spp", "backend", "precision", "light", "yaw")),
        "Unexpected scene or seed",
    )
    check(
        r["observer_deg"] == flags["observer"] and r["light_rotation_deg"] == flags["light-rotation"],
        "Scene mismatch",
    )
    check(
        o["samples"] == flags["wlr-samples"]
        and o["width"] == flags["dispersion-width"]
        and o["scale"] == 113
        and o["seed"] == r["seed"]
        and m["probe_grid"] == flags["probe-grid"],
        "Optics inputs changed",
    )
    check(
        len(panes) == len(views) == 3
        and [p["tilt"] for p in panes] == [-8, 0, 8]
        and c["transitions"] == 2,
        "Bad arc",
    )
    check(
        m["paths"] == 6 * r["width"] ** 2 * r["spp"]
        and m["depth_terminated"] == 0
        and d["statistics"]["medium_errors"] == 0,
        "Path termination or medium error",
    )
    budget = sum(m[k] for k in ["return", "leakage", "glare", "absorbed", "residual"])
    check(abs(budget - 1) < 1e-9, "Probe closure failure")

    def robust(x):
        return 0.75 * mean(x) + 0.25 * min(x)

    w = o["wlr"]
    v = robust([q["forward"] for q in views])
    alt = robust([q["index_forward"] for q in views])
    f = robust([q["fire"] for q in panes])
    mot = robust([q["motion"] for q in panes[1:]])
    row = {
        "wlr": w,
        "wlr_se": o["wlr_se"],
        "spread": v,
        "index_spread": alt,
        "fire": f,
        "motion": mot,
        "score": utility((w, v, f, mot)),
        "index_score": utility((w, alt, f, mot)),
        "extinction": m["extinction"],
        "window": m["worst_window"],
        "brightness": m["brightness"],
        "residual": m["residual"],
        "closure": abs(1 - budget),
        "paths": m["paths"],
        "mass_ct": d["geometry"]["nominal_carat_estimate"],
    }
    row["return"] = m["return"]
    check(
        all(math.isfinite(v) and v >= 0 for v in row.values())
        and all(
            row[k] <= 1.00000001
            for k in ("spread", "motion", "wlr", "extinction", "window", "return", "score")
        ),
        "Non-finite or unphysical result",
    )
    for k in ["return", "extinction", "fire"]:
        check(math.isclose(m[k], mean(p[k] for p in panes), abs_tol=1e-12), f"Wrong mean {k}")
    check(m["worst_window"] == max(q["window"] for q in panes + m["tilt_sweep"]), "Incorrect window")
    for p, t in zip(panes, views):
        check(
            p["light"] == flags["light"]
            and t["tilt"] == p["tilt"]
            and t["index_forward"] <= t["forward"] + 1e-12,
            "Inconsistent pane",
        )
    return row


def trace(binary, binary_id, cache, family, geometry, spec, scene, expected_version=VERSION):
    flags = arguments(family, geometry, spec, scene)
    key = digest(json.dumps([binary_id, flags], sort_keys=True).encode())
    path = cache / key[:2] / (key + ".json")
    if path.exists():
        data = json.loads(path.read_text())
        check(data["key"] == key and data["flags"] == flags, "Cache key mismatch")
        record = data["record"]
        check(
            data["checksum"] == digest(json.dumps(record, sort_keys=True).encode()),
            "Modified cached record",
        )
    else:
        check(binary is not None, f"Missing cached optical run {key}")
        with tempfile.TemporaryDirectory(prefix="gt-study-") as tmp:
            output = Path(tmp) / "study.json"
            cmd = [
                str(binary),
                "analyze",
                *[x for k, v in flags.items() for x in ("--" + k, str(v))],
                "--output",
                str(output),
            ]
            run = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=600)
            if run.returncode:
                raise RuntimeError(" ".join(cmd) + "\n" + run.stderr[-1200:])
            record = json.loads(output.read_text())
        summarize(record, flags)
        atomic(
            path,
            json.dumps(
                {
                    "key": key,
                    "flags": flags,
                    "record": record,
                    "checksum": digest(json.dumps(record, sort_keys=True).encode()),
                },
                allow_nan=False,
            ),
        )
    m = record["performance"]
    return {
        "key": key,
        "seconds": m["seconds"],
        "metrics": summarize(record, flags, expected_version),
        "panes": m["rocking"]["panes"],
        "views": m["optics"]["views"],
        "sweep": m["tilt_sweep"],
        "actual": manufacture(geometry, scene),
    }
