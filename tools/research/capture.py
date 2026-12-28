"""Compare fixed-exposure linear monochrome arrays to registered image-plane predictions.

See docs/research.md for the JSON contract. No fitting to measured stone brightness.
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.ndimage import map_coordinates

from .engine import atomic, check, digest
from .run import save


def disk(radius=96):
    y, x = np.mgrid[-radius:radius, -radius:radius] + 0.5
    rho = np.hypot(x, y) / radius
    m = rho < 1.0
    return x[m] / radius, y[m] / radius, np.minimum(8, (9 * rho[m]).astype(int))


def align(array, x, y, registration):
    cx, cy, radius, roll = registration
    check(radius >= 12 and np.isfinite(registration).all(), "Bad registration")
    a = math.radians(roll)
    c, s = radius * math.cos(a), radius * math.sin(a)
    return map_coordinates(
        array, [cy + s * x + c * y, cx + c * x - s * y], order=1, mode="constant", cval=np.nan
    )


def change(a, b):
    denominator = np.sum(np.abs(a) + np.abs(b))
    check(denominator > 0, "Zero signal for motion")
    return float(np.sum(np.abs(b - a)) / denominator)


def analyze(path, out):
    cfg = json.loads(path.read_text())
    check(
        cfg["linear"] is True and cfg["kind"] in ("synthetic", "measurement"),
        "Declare linear input and data origin",
    )
    for k in [
        "stone",
        "camera",
        "light",
        "band",
        "exposure",
        "gain",
        "prediction_id",
        "registration_method",
    ]:
        check(bool(cfg[k]), "Missing metadata " + k)
    hashes = {}

    def load(name, prediction=False):
        file = (path.parent / name).resolve()
        check(
            file.is_relative_to(path.parent.resolve())
            and (file.suffix == ".npy" or (prediction and file.suffix == ".pfm")),
            "Expected local NPY sensor files or NPY/PFM predictions",
        )
        hashes[name] = digest(file.read_bytes())
        if file.suffix == ".pfm":
            check(cfg["band"] == "linear RGB Y", "PFM needs band linear RGB Y")
            with file.open("rb") as data:
                check(data.readline().strip() == b"PF", "Expected RGB PFM")
                width, height = map(int, data.readline().split())
                check(
                    width > 0 and height > 0 and float(data.readline()) == -1.0,
                    "Require unscaled little-endian PFM",
                )
                rgb = np.frombuffer(data.read(), dtype="<f4").reshape(height, width, 3)[::-1]
            values = rgb @ np.array([0.2126, 0.7152, 0.0722])
        else:
            values = np.load(file, allow_pickle=False)
        check(
            values.ndim == 2 and values.dtype.kind in "uif" and np.isfinite(values).all(),
            "Need finite linear monochrome data",
        )
        return values.astype(float)

    dark, flat = map(load, [cfg["dark"], cfg["flat"]])
    check(flat.shape == dark.shape, "Inconsistent sensor shape")
    sat = cfg["saturation"]
    ref = cfg["flat_radiance"]
    check(np.isfinite([ref, sat]).all() and ref > 0 and sat > 0, "Invalid reference")
    valid = (flat - dark > 0.01 * sat) & (flat < 0.99 * sat) & (dark < 0.99 * sat)
    x, y, bin_id = disk()
    profiles, frames, motion = [], [], []
    seen = set()
    common = None
    for seq in cfg["sequences"]:
        key = seq["repeat"]
        check(key not in seen, "Duplicate repeat")
        seen.add(key)
        angles = [q["angle"] for q in seq["frames"]]
        check(
            len(angles) >= 2 and np.isfinite(angles).all() and min(np.diff(angles)) > 0,
            "Require increasing angles",
        )
        check(common is None or angles == common, "Mismatched repeats")
        common = angles
        previous = None
        for q in seq["frames"]:
            raw = load(q["sensor"])
            pred = load(q["prediction"], True)
            check(raw.shape == flat.shape and np.min(pred) >= 0, "Sensor shape or negative prediction")
            use = valid & (raw < 0.99 * sat)
            corrected = np.divide(
                (raw - dark) * ref, flat - dark, where=use, out=np.full_like(raw, np.nan)
            )
            measured = align(corrected, x, y, q["registration"])
            predicted = align(pred, x, y, q["prediction_registration"])
            ok = np.isfinite(measured) & np.isfinite(predicted)
            check(ok.mean() >= 0.99, "Over 1% of disk missing or near clipping")
            point = {"kind": cfg["kind"], "repeat": key, "angle": q["angle"]}

            def record(mask, measured=measured, predicted=predicted, point=point):
                check(mask.sum() > 0, "Empty comparison")
                a, b = measured[mask], predicted[mask]
                return dict(
                    **point,
                    valid=int(mask.sum()),
                    measured=float(a.mean()),
                    predicted=float(b.mean()),
                    bias=float((b - a).mean()),
                    pixel_mae=float(np.abs(b - a).mean()),
                )

            frames.append(dict(**record(ok), coverage=float(ok.mean())))
            for ring in range(9):
                profiles.append(dict(**record(ok & (bin_id == ring)), ring=ring))
            if previous is not None:
                pm, pp, pok, last = previous
                both = pok & ok
                m, p = change(pm[both], measured[both]), change(pp[both], predicted[both])
                motion.append(
                    dict(
                        **point,
                        from_angle=last,
                        valid=int(both.sum()),
                        measured=m,
                        predicted=p,
                        bias=p - m,
                    )
                )
            previous = measured, predicted, ok, q["angle"]
    check(len(seen) >= 2, "At least two repeated acquisitions required")
    stats = []
    for label, rows in [("disk", frames), ("image_change", motion)]:
        for a in sorted({r["angle"] for r in rows}):
            subset = [r for r in rows if r["angle"] == a]
            bias = np.array([r["bias"] for r in subset])
            stats.append(
                {
                    "kind": cfg["kind"],
                    "metric": label,
                    "angle": a,
                    "repeats": len(subset),
                    "mean_bias": float(bias.mean()),
                    "repeat_sd": float(bias.std(ddof=1)),
                    "repeat_se": float(bias.std(ddof=1) / np.sqrt(len(subset))),
                }
            )
    for name, rows in [
        ("images", frames),
        ("profiles", profiles),
        ("image-change", motion),
        ("repeatability", stats),
    ]:
        save(out / (name + ".csv"), rows)
    atomic(
        out / "capture.json", json.dumps({"config": cfg, "sha256": hashes}, indent=2, allow_nan=False)
    )
    return stats


def fixture(root):
    """Synthetic gain field with known response, two repeats and three angles."""
    root.mkdir(exist_ok=False, parents=True)
    y, x = np.mgrid[:160, :160]
    gain = 1.0 + (x - y) / 600
    dark = np.full_like(gain, 64.0)
    flat = dark + gain * 1200
    cfg = {
        "kind": "synthetic",
        "linear": True,
        "stone": "test",
        "band": "ideal Y",
        "camera": "synthetic",
        "gain": 1.0,
        "exposure": 1.0,
        "light": "unit",
        "prediction_id": "analytic",
        "registration_method": "known",
        "saturation": 4095.0,
        "flat_radiance": 1.0,
        "dark": "dark.npy",
        "flat": "flat.npy",
        "sequences": [],
    }
    np.save(root / "dark.npy", dark)
    np.save(root / "flat.npy", flat)
    for j in range(2):
        seq = {"repeat": j, "frames": []}
        for a in [-8, 0, 8]:
            prefix = f"{j}_{a}"
            signal = 0.75 + (x - 80) * a / 2200
            q = {
                "angle": a,
                "sensor": prefix + "raw.npy",
                "prediction": prefix + "pred.npy",
                "registration": [80, 80, 64, 0],
                "prediction_registration": [80, 80, 64, 0],
            }
            np.save(root / q["sensor"], dark + (flat - dark) * signal)
            np.save(root / q["prediction"], signal)
            seq["frames"].append(q)
        cfg["sequences"].append(seq)
    atomic(root / "capture.json", json.dumps(cfg, indent=2))
    return root / "capture.json"


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--input", type=Path)
    g.add_argument("--fixture", type=Path)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    print(analyze(args.input or fixture(args.fixture), args.output))
