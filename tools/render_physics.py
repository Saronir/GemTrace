#!/usr/bin/env python3
"""Reproduce the v0.2 polarization and illuminant comparisons with GemTrace.

Requires only the Python standard library and a compiled GemTrace executable.
PNG, linear PFM, and a settings/statistics JSON accompany every scene.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import time

from render_examples import resolve_binary


SCENES = (
    ("01-diamond-stokes", "Full Stokes · no analyzer", "round", "diamond", "d65", "beauty", "on", "none"),
    ("02-diamond-analyzer-0", "Analyzer 0°", "round", "diamond", "d65", "beauty", "on", "0"),
    ("03-diamond-analyzer-90", "Analyzer 90°", "round", "diamond", "d65", "beauty", "on", "90"),
    ("04-diamond-scalar", "Scalar Fresnel approximation", "round", "diamond", "d65", "beauty", "off", "none"),
    ("05-diamond-dolp", "Linear polarization degree · 550 nm", "round", "diamond", "d65", "dolp", "on", "none"),
    ("06-diamond-docp", "Circular polarization magnitude · 550 nm", "round", "diamond", "d65", "docp", "on", "none"),
    ("07-sapphire-d65", "Sapphire · CIE D65", "emerald", "sapphire", "d65", "beauty", "on", "none"),
    ("08-sapphire-d50", "Sapphire · CIE D50", "emerald", "sapphire", "d50", "beauty", "on", "none"),
    ("09-sapphire-a", "Sapphire · CIE A", "emerald", "sapphire", "a", "beauty", "on", "none"),
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="build/gemtrace")
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--spp", type=int, default=512)
    parser.add_argument("--threads", type=int, default=0)
    parser.add_argument("--output", type=Path, default=Path("renders/v0.2"))
    args = parser.parse_args()
    if not 1 <= args.size <= 8192 or not 1 <= args.spp <= 1048576 or not 0 <= args.threads <= 1024:
        parser.error("Invalid image size, sample count, or worker count")
    binary = resolve_binary(args.binary)
    args.output.mkdir(parents=True, exist_ok=True)
    for number, (stem, title, cut, material, source, mode, polarization, analyzer) in enumerate(SCENES, 1):
        command = [binary, "render", "--cut", cut, "--material", material,
                   "--width", str(args.size), "--height", str(args.size),
                   "--spp", str(args.spp), "--threads", str(args.threads),
                   "--max-depth", "192", "--seed", "42", "--yaw", "25",
                   "--elevation", "65", "--fov", "30", "--exposure", "0",
                   "--light", "studio", "--background", "dark",
                   "--illuminant", source, "--mode", mode,
                   "--polarization", polarization, "--analyzer", analyzer,
                   "--linear", "--output", str(args.output / (stem + ".png"))]
        print(f"[{number}/{len(SCENES)}] {title}", flush=True)
        start = time.perf_counter()
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            print(result.stdout + result.stderr)
            return result.returncode
        print(f"  {time.perf_counter()-start:.2f} s; {stem}.png", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
