"""Face-up radiance basis shared by the viewer and the release study (stdlib only)."""

import csv
import json
import math
import subprocess
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "reference"
BANDS = ("hood", "sky", "horizon", "ground")
FIELDS = ("table", "crown", "pavilion", "star", "lower_half", "girdle", "culet")
LIMIT = threading.BoundedSemaphore(1)


def stones():
    with (ROOT / "gia-stones.csv").open() as f:
        return {
            r["id"]: {k: float(r[k]) / (1 if k in ("crown", "pavilion") else 100) for k in FIELDS}
            for r in csv.DictReader(f)
        }


def trace(binary, path, geometry, *, size=96, grid=3, hood=15, nm=550, threads=2, read_only=False):
    # Same magnification, ideal 6.5 mm diameter for all plate comparisons.
    if not read_only:
        cmd = [
            str(binary),
            "literature",
            "--profile",
            "gia",
            "--method",
            "camera",
            "--width",
            str(size),
            "--camera-grid",
            str(grid),
            "--camera-nm",
            str(nm),
            "--hood",
            str(hood),
            "--threads",
            str(threads),
            "--output",
            str(path),
        ]
        for name in FIELDS:
            cmd.extend(("--" + name.replace("_", "-"), str(geometry[name])))
        subprocess.run(cmd, check=True, timeout=120, stdout=subprocess.DEVNULL)
    report = json.loads(path.read_text())
    cam = report["literature"]["camera"]
    if (
        report["version"] != "0.30.0"
        or report["literature"]["width"] != size
        or report["method"] != "camera"
        or report["profile"] != "gia"
        or (cam["grid"], cam["hood_deg"], cam["nm"]) != (grid, hood, nm)
        or report["geometry"]["diameter"] != 6.5
        or not all(math.isclose(report["geometry"][k], geometry[k]) for k in FIELDS)
        or not 0 <= cam["residual"] < 0.001
        or abs(sum(cam["fractions"]) + cam["residual"] - 1) > 1e-9
    ):
        raise ValueError("Unexpected camera result or open energy budget")
    return cam


def pixels(path):
    with path.with_name(path.stem + "-basis.csv").open() as stream:
        rows = csv.reader(stream)
        if next(rows) != ["coverage", *BANDS, "residual"]:
            raise ValueError("Unexpected camera columns")
        for row in rows:
            a = list(map(float, row))
            if len(a) != 6 or not all(-1e-12 <= v <= 1 + 1e-12 for v in a) or abs(a[0] - sum(a[1:])) > 1e-9:
                raise ValueError("Invalid pixel or open energy budget")
            yield a


def live(binary, data):
    """Bounded, local-only camera job. Never accept a file, CLI switch or shell text."""
    fields = {"stone", "hood", "nm", "grid"}
    if not isinstance(data, dict) or set(data) not in (fields, fields | {"geometry"}):
        raise ValueError("Supply stone, hood, nm and grid")
    table = stones()
    key, hood, nm, grid = (data[k] for k in ("stone", "hood", "nm", "grid"))
    if (
        not isinstance(key, str)
        or key not in table
        or not all(type(v) is int for v in (hood, nm, grid))
        or not 0 <= hood <= 45
        or not 380 <= nm <= 780
        or grid not in (1, 2, 3, 4)
    ):
        raise ValueError("Choose a listed diamond, hood 0–45°, 380–780 nm and grid 1–4")
    geometry = data.get("geometry", table[key])
    if (
        not isinstance(geometry, dict)
        or set(geometry) != set(FIELDS)
        or any(type(v) not in (int, float) or not math.isfinite(v) for v in geometry.values())
        or any(
            not lo <= geometry[k] <= hi
            for k, (lo, hi) in zip(
                FIELDS, ((0.3, 0.8), (10, 46), (30, 55), (0.2, 0.9), (0.25, 0.95), (0.005, 0.12), (0, 0.2))
            )
        )
    ):
        raise ValueError(
            "Check all seven numeric proportions. Table, star, lower half, girdle and culet are fractions."
        )
    if not LIMIT.acquire(blocking=False):
        raise ValueError("Another camera calculation is running")
    try:
        with tempfile.TemporaryDirectory(prefix="gemtrace-camera-") as tmp:
            path = Path(tmp) / "view.json"
            cam = trace(binary, path, geometry, hood=hood, nm=nm, grid=grid)
            rows = [[round(x, 7) for x in row[1:5]] for row in pixels(path)]
            if len(rows) != 96 * 96:
                raise ValueError("Incomplete basis")
            return {"camera": cam, "pixels": rows, "width": 96, "stone": key, "geometry": geometry}
    except (OSError, subprocess.SubprocessError, KeyError) as exc:
        raise ValueError(
            "Check that the facets fit without overlap and the executable is v0.30.0."
        ) from exc
    finally:
        LIMIT.release()


def document(data=None, token=""):
    """Same self-contained interface on disk and in the live viewer."""
    if data is None:
        data = (ROOT / "bench.json").read_text(encoding="utf-8")
    if json.loads(data)["version"] not in ("0.22.0", "0.23.0", "0.24.0", "0.25.0", "0.26.0", "0.27.0", "0.28.0", "0.29.0", "0.30.0"):
        raise ValueError("Rebuild the v0.30.0 experiment report")
    template = (ROOT.parent / "experiments.html").read_text(encoding="utf-8")
    return template.replace("__GEMTRACE_TOKEN__", token).replace("__BENCH__", data.replace("<", "\\u003c"))
