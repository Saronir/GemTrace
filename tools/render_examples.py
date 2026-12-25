#!/usr/bin/env python3
"""Render six gemstone examples using the compiled C++ renderer.

Run from the project directory:
    python3 tools/render_examples.py --quick
    python3 tools/render_examples.py --size 512 --spp 2048 --threads 8

Only the Python standard library is required. Images and the renderer's JSON
sidecars are written to --output. This script never runs scenes concurrently.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import time


SCENES = (
    ("01-round-diamond", "Round diamond", "round", "diamond"),
    ("02-old-european-diamond", "Old European diamond", "old-european", "diamond"),
    ("03-emerald-sapphire", "Emerald-cut sapphire", "emerald", "sapphire"),
    ("04-radiant-yellow-diamond", "Radiant yellow diamond", "radiant", "yellow-diamond"),
    ("05-cushion-pink-spinel", "Cushion pink spinel", "cushion", "pink-spinel"),
    ("06-emerald-grey-spinel", "Emerald-cut grey spinel", "emerald", "grey-spinel"),
)


def resolve_binary(value: str) -> str:
    candidate = Path(value).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())
    located = shutil.which(value)
    if located:
        return located
    raise ValueError(f"Renderer not found: {value}. Build GemTrace first or pass --binary.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary", default="build/gemtrace", help="Renderer executable (default: build/gemtrace)")
    parser.add_argument("--size", type=int, default=384, help="Square image width and height (default: 384)")
    parser.add_argument("--spp", type=int, default=1024, help="Wavelength paths per pixel (default: 1024)")
    parser.add_argument("--threads", type=int, default=0, help="CPU workers; 0 selects hardware concurrency")
    parser.add_argument("--output", type=Path, default=Path("renders/gallery"), help="Output directory (default: renders/gallery)")
    parser.add_argument("--quick", action="store_true", help="Cap image size at 256 and samples per pixel at 128")
    parser.add_argument("--linear", action="store_true", help="Also save unclipped linear RGB PFM files")
    args = parser.parse_args()
    if not 1 <= args.size <= 8192:
        parser.error("--size must be between 1 and 8192")
    if not 1 <= args.spp <= 1048576:
        parser.error("--spp must be between 1 and 1048576")
    if not 0 <= args.threads <= 1024:
        parser.error("--threads must be between 0 and 1024")
    if args.quick:
        args.size = min(args.size, 256)
        args.spp = min(args.spp, 128)
    try:
        binary = resolve_binary(args.binary)
        output = args.output.expanduser().resolve()
        output.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    started = time.perf_counter()
    print(f"Six scenes · {args.size} × {args.size} · {args.spp} samples/pixel · {output}", flush=True)
    for number, (stem, title, cut, material) in enumerate(SCENES, start=1):
        target = output / f"{stem}.png"
        command = [
            binary, "render", "--cut", cut, "--material", material,
            "--width", str(args.size), "--height", str(args.size),
            "--spp", str(args.spp), "--threads", str(args.threads),
            "--max-depth", "160", "--seed", "42",
            "--yaw", "25", "--elevation", "65", "--exposure", "0",
            "--light", "studio", "--background", "dark", "--output", str(target),
        ]
        if args.linear:
            command.append("--linear")
        print(f"[{number}/{len(SCENES)}] {title} … ", end="", flush=True)
        scene_started = time.perf_counter()
        try:
            completed = subprocess.run(command, text=True, capture_output=True, check=False)
        except OSError as error:
            print("failed", flush=True)
            print(f"Cannot run renderer: {error}", file=sys.stderr)
            return 1
        if completed.returncode:
            print("failed", flush=True)
            if completed.stdout.strip():
                print(completed.stdout.rstrip(), file=sys.stderr)
            if completed.stderr.strip():
                print(completed.stderr.rstrip(), file=sys.stderr)
            return completed.returncode if completed.returncode > 0 else 1
        print(f"{time.perf_counter() - scene_started:.2f} s → {target.name}", flush=True)
    print(f"Finished all six scenes in {time.perf_counter() - started:.2f} s.", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nRendering interrupted.", file=sys.stderr)
        raise SystemExit(130)
