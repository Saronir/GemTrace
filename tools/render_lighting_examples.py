#!/usr/bin/env python3
"""Render matched lighting examples with the actual GemTrace executable."""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import html
import json
import math
from pathlib import Path
import shlex
import subprocess
import sys

from benchmark_gpu import read_pfm, render_failure_message


ROOT = Path(__file__).resolve().parents[1]
LIGHTS = ("studio", "soft-window", "light-tent", "stripboxes")
MATERIALS = ("diamond", "ruby", "sapphire", "pink-spinel", "grey-spinel",
             "yellow-diamond", "blue-diamond", "clear-spinel", "fused-silica")
LABELS = {"studio": "Original studio", "soft-window": "Soft window",
          "light-tent": "Catalogue tent", "stripboxes": "Stripboxes"}


def gallery(output, report):
    cards = []
    for row in report["renders"]:
        png = output / row["png"]
        encoded = base64.b64encode(png.read_bytes()).decode("ascii")
        caption = html.escape(f"{row['material']} · {LABELS[row['light']]}")
        actual = html.escape(f"{row['backend']} / {row['precision']} · {row['render_seconds']:.3f} s")
        cards.append(f'<figure><img src="data:image/png;base64,{encoded}" alt="{caption}">'
                     f'<figcaption><strong>{caption}</strong><span>{actual}</span></figcaption></figure>')
    settings = html.escape(json.dumps(report["common_settings"], indent=2))
    document = f'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GemTrace lighting comparison</title>
<style>
body{{margin:0;background:#171b18;color:#e7ece5;font:15px/1.55 system-ui,sans-serif}}
main{{max-width:1280px;margin:auto;padding:28px}}h1{{font-size:28px;letter-spacing:-.6px;margin:0 0 12px}}
p{{max-width:82ch;color:#bec9bd}}.grid{{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin:24px 0}}
figure{{margin:0;background:#232a24;border:1px solid #3a473b;border-radius:8px;overflow:hidden}}
img{{display:block;width:100%;height:auto}}figcaption{{padding:12px}}strong,span{{display:block}}span{{font-size:12px;color:#b8c5b5}}
details{{border-top:1px solid #3a473b;padding-top:16px}}pre{{white-space:pre-wrap;font-size:12px}}
@media(max-width:850px){{.grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
@media(max-width:430px){{main{{padding:16px}}.grid{{grid-template-columns:1fr}}}}
</style><main><h1>GemTrace lighting comparison</h1>
<p>Actual GemTrace renders at {report['common_settings']['size']} × {report['common_settings']['size']} pixels,
{report['common_settings']['spp']} wavelength paths per pixel. Camera, geometry, illuminant, exposure,
dispersion and polarization are held fixed while the lighting rig changes. Images are ordered by material,
then lighting setup.
These images have no denoising, compositing or colour edits.</p>
<p>The caption identifies the backend that actually ran. Render times are provenance, not a paired CPU/GPU
benchmark. This comparison does not reproduce unknown settings from an uploaded reference image.</p>
<div class="grid">{''.join(cards)}</div>
<details><summary>Reproducibility settings</summary><pre>{settings}</pre></details>
<p>The accompanying PNG, linear PFM, JSON and log files retain the raw outputs. The viewer can use
the same lighting controls; source size and edge softness affect the light field, while exposure changes display only.</p>
</main></html>'''
    (output / "lighting-comparison.html").write_text(document, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "build" / "gemtrace")
    parser.add_argument("--backend", choices=("cpu", "hip", "auto"), default="cpu")
    parser.add_argument("--precision", choices=("auto", "double", "float"), default="auto")
    parser.add_argument("--device", default="auto")
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--spp", type=int, default=1024)
    parser.add_argument("--threads", type=int, default=0)
    parser.add_argument("--yaw", type=float, default=25)
    parser.add_argument("--elevation", type=float, default=25)
    parser.add_argument("--materials", nargs="+", choices=MATERIALS, default=["diamond", "ruby"])
    parser.add_argument("--lights", nargs="+", choices=LIGHTS, default=list(LIGHTS))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not 16 <= args.size <= 1536 or not 1 <= args.spp <= 4096 or not 0 <= args.threads <= 128:
        parser.error("Use size 16–1536, spp 1–4096, and threads 0–128.")
    if not math.isfinite(args.yaw) or not math.isfinite(args.elevation) or abs(args.elevation) > 89:
        parser.error("Camera yaw must be finite and elevation must be within ±89 degrees.")
    if len(set(args.materials)) != len(args.materials) or len(set(args.lights)) != len(args.lights):
        parser.error("Materials and lights must not contain duplicates.")
    if args.backend == "cpu" and args.precision == "float":
        parser.error("CPU rendering uses double precision.")
    binary = args.binary.expanduser().resolve()
    if not binary.is_file():
        parser.error(f"Renderer does not exist: {binary}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ")
    output = (args.output or ROOT / "renders" / f"lighting-comparison-{stamp}").expanduser().resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error("Output directory must be new or empty; existing results are preserved.")
    output.mkdir(parents=True, exist_ok=True)
    report = {"status": "running", "created_utc": stamp,
              "binary": str(binary), "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
              "common_settings": {"size": args.size, "spp": args.spp, "seed": 42, "cut": "round",
                  "diameter_mm": 6.5, "yaw_deg": args.yaw, "elevation_deg": args.elevation,
                  "fov_deg": 30, "illuminant": "d65", "background": "light", "exposure": 0,
                  "dispersion_scale": 1, "absorption_scale": 1, "polarization": "on", "analyzer": "none", "max_depth": 192,
                  "light_rotation_deg": 0, "light_size": 1, "light_fill": 1, "light_softness": "auto"},
              "renders": []}
    report_path = output / "comparison.json"
    try:
        for material in args.materials:
            for light in args.lights:
                stem = f"{material}-{light}"
                png, log = output / f"{stem}.png", output / f"{stem}.log"
                command = [str(binary), "render", "--backend", args.backend, "--precision", args.precision,
                    "--device", args.device, "--width", str(args.size), "--height", str(args.size),
                    "--spp", str(args.spp), "--threads", str(args.threads), "--seed", "42", "--max-depth", "192",
                    "--cut", "round", "--material", material, "--diameter", "6.5", "--yaw", str(args.yaw),
                    "--elevation", str(args.elevation), "--fov", "30", "--exposure", "0",
                    "--light", light, "--illuminant", "d65", "--background", "light",
                    "--light-rotation", "0", "--light-size", "1", "--light-fill", "1", "--light-softness", "auto",
                    "--polarization", "on", "--analyzer", "none", "--dispersion-scale", "1",
                    "--absorption-scale", "1", "--output", str(png), "--linear"]
                print(f"Rendering {material}, {light}: {args.size}×{args.size}, {args.spp} spp", flush=True)
                with log.open("x", encoding="utf-8") as stream:
                    stream.write(shlex.join(command) + "\n\n");stream.flush()
                    completed = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
                if completed.returncode:
                    raise RuntimeError(render_failure_message(f"Renderer returned {completed.returncode}", log))
                metadata = json.loads(png.with_suffix(".json").read_text())
                stats, compute, rendered = metadata["statistics"], metadata["compute"], metadata["render"]
                if args.backend != "auto" and compute["backend"] != args.backend:
                    raise RuntimeError("Renderer used a different backend from the requested one.")
                if args.precision != "auto" and compute["precision"] != args.precision:
                    raise RuntimeError("Renderer used a different precision from the requested one.")
                if rendered["light"] != light or rendered["width"] != args.size or rendered["height"] != args.size or rendered["spp"] != args.spp:
                    raise RuntimeError("Render settings do not match the requested comparison.")
                expected = args.size * args.size * args.spp
                terminal = sum(stats[k] for k in ("escaped", "roulette_terminated", "depth_terminated", "absorbed_underflow", "medium_errors"))
                if stats["paths"] != expected or terminal != expected or stats["medium_errors"]:
                    raise RuntimeError("Path count or medium consistency failed.")
                read_pfm(png.with_suffix(".pfm"), expected_size=(args.size, args.size))
                if png.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
                    raise RuntimeError("Invalid PNG output.")
                row = {"material": material, "light": light, "png": png.name,
                       "backend": compute["backend"], "precision": compute["precision"],
                       "device_name": compute.get("device_name", ""), "render_seconds": stats["seconds"],
                       "statistics": stats, "command": command}
                report["renders"].append(row)
                report_path.write_text(json.dumps(report, indent=2) + "\n")
                print(f"  actual {row['backend']}/{row['precision']}: {stats['seconds']:.3f} s; "
                      f"medium errors={stats['medium_errors']}, depth terminations={stats['depth_terminated']}", flush=True)
        report["status"] = "complete"
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        gallery(output, report)
        print(f"Gallery: {output / 'lighting-comparison.html'}")
        return 0
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        report["status"] = "failed";report["error"] = str(error)
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        print(f"Comparison stopped: {error}\nPartial outputs retained at {output}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        report["status"] = "interrupted"
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        print(f"Interrupted; partial outputs retained at {output}", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
