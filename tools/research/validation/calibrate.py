"""Prepare a registered, linear camera sequence for the validation study.

The template is deliberately empty. Conversion needs measured dark frames,
flat fields, a silhouette, exposure-centre angles and real acquisition metadata.
"""

import argparse
import json
import math
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from ..engine import check
from ..firelab.protocol import encode
from .physical import inspect

# Match the order accepted by the renderer. Named inputs avoid swapping
# girdle and culet or supplying percentages where fractions are needed.
GEOMETRY = {
    "table_fraction": (0.10, 0.88),
    "crown_deg": (5, 75),
    "pavilion_deg": (5, 80),
    "culet_fraction": (0, 0.25),
    "lower_half_fraction": (0.25, 0.90),
    "girdle_fraction": (0.001, 0.20),
}
FIELDS = (
    "source",
    "calibration",
    "linear_luminance",
    "saturation_dn",
    "cut",
    "material",
    "light",
    "field_deg",
    "yaw_deg",
    "diameter_mm",
    "fwhm_arcmin",
    "exposure_s",
    "speed_deg_s",
)


def template():
    return {**dict.fromkeys(FIELDS), "geometry": dict.fromkeys(GEOMETRY)}


def metadata(info):
    check(
        isinstance(info, dict) and set(info) == set(template()),
        "Use the acquisition template and fill every field",
    )
    check(info["source"] == "measurement", "Declare a physical measurement")
    check(
        info["linear_luminance"] is True, "Need a calibrated linear luminance channel"
    )
    check(
        isinstance(info["calibration"], str) and info["calibration"].strip(),
        "Provide a calibration record identifier",
    )
    sat = info["saturation_dn"]
    check(
        type(sat) in (float, int) and math.isfinite(sat) and sat > 0,
        "Provide a positive saturation code in raw digital numbers",
    )
    g = info["geometry"]
    check(
        isinstance(g, dict) and g.keys() == GEOMETRY.keys(),
        "Fill in all six named geometry coordinates",
    )
    for key, (lo, hi) in GEOMETRY.items():
        v = g[key]
        check(
            type(v) in (float, int) and lo <= v <= hi,
            f"Use a {key} between {lo} and {hi}",
        )
    check(
        g["culet_fraction"]
        < min(
            g["table_fraction"], (1 - g["lower_half_fraction"]) * math.cos(math.pi / 8)
        ),
        "Culet too large for these lower halves and table",
    )
    check(
        type(info["diameter_mm"]) in (int, float)
        and 0.01 <= info["diameter_mm"] <= 100,
        "Use diameter_mm between 0.01 and 100",
    )
    return dict(info, geometry=[g[k] for k in GEOMETRY])


def correct(arrays, saturation):
    """Flat-field a single linear channel at constant gain and exposure."""
    import numpy as np

    check(
        {"raw", "angles", "mask", "dark", "flat"} <= set(arrays),
        "Expected raw, angles, mask, dark and flat arrays",
    )
    raw, mask = arrays["raw"], arrays["mask"]
    check(
        raw.ndim == 3
        and len(raw) >= 3
        and 12 <= raw.shape[1] <= 384
        and raw.shape[1] == raw.shape[2],
        "Expected raw shape (frames, side, side)",
    )
    check(
        mask.shape in (raw.shape[1:], raw.shape)
        and mask.dtype.kind in "biu"
        and np.all((mask == 0) | (mask == 1)),
        "Expected a binary mask matching raw",
    )
    mask = np.broadcast_to(mask.astype(bool), raw.shape)
    check(mask.any(axis=(1, 2)).all(), "Every frame needs visible gem pixels")
    support = mask.any(axis=0)

    def counts(data, visible, label):
        check(data.dtype.kind in "fiu", f"Expected numeric {label}")
        used = data[visible]
        check(
            np.isfinite(used).all() and (used >= 0).all(),
            f"Invalid {label} values inside the gem mask",
        )
        check(
            (used < saturation).all(), f"Saturated {label} samples inside the gem mask"
        )
        return np.where(visible, data, 0).astype(float)

    def master(key):
        plane = arrays[key]
        if plane.ndim == 2:
            plane = plane[None, ...]
        check(
            plane.ndim == 3 and len(plane) and plane.shape[1:] == raw.shape[1:],
            f"Expected {key} frame or stack registered to raw",
        )
        # Check each original exposure before averaging. A saturated pixel
        # can otherwise be hidden by valid measurements at the same location.
        return counts(plane, np.broadcast_to(support, plane.shape), key).mean(axis=0)

    dark = master("dark")
    response = master("flat") - dark
    check(
        (response[support] > 0).all(), "Flat field must exceed dark throughout the mask"
    )
    gain = np.ones_like(response)
    gain[support] = np.median(response[support]) / response[support]
    signal = counts(raw, mask, "raw") - dark
    negative = int(((signal < 0) & mask).sum())
    luma = np.where(mask, np.maximum(signal, 0) * gain, np.nan)
    check(np.isfinite(luma[mask]).all(), "Nonfinite corrected signal")
    return luma, dict(
        visible=int(mask.sum()),
        clamped=negative,
        min_gain=float(gain[support].min()),
        max_gain=float(gain[support].max()),
    )


def convert(raw_path, metadata_path, output):
    """Publish only after the downstream reader accepts the entire sequence."""
    import numpy as np

    check(output.suffix == ".npz", "Choose an output ending in .npz")
    check(not output.exists(), "Output already exists. Choose a fresh file")
    info = metadata(json.loads(metadata_path.read_text(encoding="utf8")))
    source = np.load(raw_path, allow_pickle=False)
    check(isinstance(source, np.lib.npyio.NpzFile), "Expected raw NPZ archive")
    with source as arrays, np.errstate(over="raise", divide="raise", invalid="raise"):
        y, report = correct(arrays, info["saturation_dn"])
        angles = arrays["angles"]
    info["flat_field"] = report
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as work:
        part = Path(work) / "recording.npz"
        np.savez_compressed(
            part, luma=y, angles=angles, metadata=np.array(encode(info))
        )
        item, _, _ = inspect(part)
        # Same filesystem and exclusive creation. Concurrent readers never
        # see an incomplete archive, even during an acquisition session.
        os.link(part, output)
    return dict(report, frames=item["frames"], side=item["side"], sha256=item["sha256"])


def cli(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("template", help="Write a blank acquisition JSON").add_argument(
        "output", type=Path
    )
    converter = actions.add_parser("convert", help="Correct registered linear NPZ data")
    converter.add_argument("raw", type=Path)
    converter.add_argument("metadata", type=Path)
    converter.add_argument("output", type=Path)
    actions.add_parser("check", help="Inspect an existing measurement").add_argument(
        "recording", type=Path
    )
    args = parser.parse_args(argv)
    if args.action == "template":
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf8") as f:
            json.dump(template(), f, indent=2)
            f.write("\n")
        print("Fill in measured settings. See docs/calibrate27.md")
    elif args.action == "check":
        print(encode(inspect(args.recording)[0]))
    else:
        report = convert(args.raw, args.metadata, args.output)
        print(encode(report))
        if report["clamped"]:
            print(
                "Some samples were below dark. Review calibration before use.",
                file=sys.stderr,
            )


if __name__ == "__main__":
    try:
        cli()
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        ArithmeticError,
        ImportError,
        BadZipFile,
        EOFError,
    ) as exc:
        sys.exit(f"Camera preparation failed: {exc}")
