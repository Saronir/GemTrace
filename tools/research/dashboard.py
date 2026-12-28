"""Offline and live convergence reader. The local viewer only needs the standard library."""

import csv
import io
import json
import math
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

from .convergence import get_record, jobs, protocol
from .engine import check, digest

_lock = threading.Lock()


def document(path=None, token=""):
    here = Path(__file__).resolve().parent
    data = json.loads((path or here.parent / "reference" / "precision.json").read_text(encoding="utf8"))
    html = (here / "convergence.html").read_text(encoding="utf8")
    return html.replace("__TOKEN__", json.dumps(token)).replace(
        "__STUDY__", json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    )


def frames(text):
    panes = [{}, {}, {}]
    for row in csv.DictReader(io.StringIO(text)):
        panes[int(row["pane"])][int(row["pixel"])] = (int(row["facet"]), float(row["Y"]))
    return panes


def stationary(a, b):
    delta = light = 0.0
    check(a.keys() == b.keys(), "Mismatched camera masks")
    accum = {}
    for p, (f, y) in a.items():
        other, z = b[p]
        check(f == other, "Mismatched facets")
        u, v = accum.get(f, (0.0, 0.0))
        accum[f] = (u + y, v + z)
    for x, y in accum.values():
        x, y = max(0.0, x), max(0.0, y)
        delta += abs(x - y)
        light += x + y
    return delta / light if light else 0.0


def live(binary, data):
    if not isinstance(data, dict) or set(data) != {"family", "light", "seed", "spp"}:
        raise ValueError("Expected family, light, seed and spp")
    f, rig, seed, n = [data[k] for k in ("family", "light", "seed", "spp")]
    check(f in ("oec", "round") and rig in ("studio", "stripboxes", "soft-window"), "Unsupported case")
    check(type(n) is int and n in (8, 32, 128, 512), "Choose 8, 32, 128 or 512 paths per pixel")
    check(type(seed) is int and 0 <= seed < 2**31, "Seed must be an integer between 0 and 2147483647")
    check(_lock.acquire(blocking=False), "A live convergence measurement is already running")
    try:
        cfg = protocol("study", seed, digest(Path(binary).read_bytes()))
        cfg.update(lights=[rig], levels=[n], replicates=2, cases={f: cfg["cases"][f]})
        tasks = list(jobs(cfg))[:3]
        with tempfile.TemporaryDirectory(prefix="gemtrace-split-") as temp:

            def trace_one(job):
                meta, flags = job
                m, _, txt = get_record(Path(temp), cfg, flags, binary)
                return (
                    {k: m[k] for k in ("brightness", "motion", "fire", "extinction")},
                    frames(txt),
                    meta,
                )

            with ThreadPoolExecutor(max_workers=3) as pool:
                results = list(pool.map(trace_one, tasks))
        output = []
        base = results[0][1]
        for values, images, meta in results:
            values["stationary"] = mean(stationary(x, y) for x, y in zip(base, images, strict=True))
            values["seed"] = meta["seed"]
            values["wavelength_seed"] = meta["wavelength_seed"]
            raster = [None] * (cfg["width"] ** 2)
            for i, (_, value) in images[1].items():
                check(math.isfinite(value), "Nonfinite luminance")
                raster[i] = value
            output.append(dict(**values, center=raster))
        return {"case": f + "-" + rig, "width": cfg["width"], "spp": n, "seed": seed, "arms": output}
    except (subprocess.SubprocessError, OSError, RuntimeError) as exc:
        raise ValueError(
            "CPU convergence render failed. Check the binary version and renderer log."
        ) from exc
    finally:
        _lock.release()
