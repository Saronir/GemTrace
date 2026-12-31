#!/usr/bin/env python3
"""Render the v0.5 lighting, filters, crystal and catalogue examples on CPU."""
from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import html
import json
from pathlib import Path
import shlex
import subprocess
import sys

from benchmark_gpu import read_pfm, render_failure_message, TERMINATIONS

ROOT = Path(__file__).resolve().parents[1]


def cases():
    rows = []

    def add(group, stem, title, **settings):
        rows.append({"group": group, "stem": stem, "title": title, "settings": settings})

    for material, cut in (("diamond", "round"), ("ruby", "oval")):
        for light in ("soft-window", "dark-field"):
            add("Lighting", f"{material}-{light}", f"{material.title()} · {light}",
                material=material, cut=cut, light=light)
    for label, source, analyzer in (("Unfiltered", "none", "none"),
                                     ("Parallel filters", "0", "0"),
                                     ("Crossed filters", "0", "90")):
        add("Filters", f"ruby-filters-{source}-{analyzer}", label,
            material="ruby", cut="asscher", light="soft-window",
            **{"source-polarizer": source, "analyzer": analyzer})
    for stem, title, mode, yaw, elevation, source, analyzer in (
        ("scalar", "Calcite · scalar index", "off", 0, 90, "none", "none"),
        ("axis-vertical", "Calcite · uniaxial, vertical axis", "uniaxial", 0, 90, "none", "none"),
        ("axis-tilted", "Calcite · uniaxial, tilted axis", "uniaxial", 45, 25, "none", "none"),
        ("axis-tilted-crossed", "Calcite · tilted axis, crossed filters", "uniaxial", 45, 25, "0", "90"),
    ):
        add("Crystal transport", "calcite-" + stem, title, material="calcite", cut="asscher",
            light="dark-field", birefringence=mode,
            **{"optic-axis-yaw": yaw, "optic-axis-elevation": elevation,
               "source-polarizer": source, "analyzer": analyzer})
    for cut, material in (("oval", "aquamarine"), ("pear", "amethyst"),
                          ("marquise", "citrine"), ("asscher", "emerald"),
                          ("baguette", "grey-spinel"), ("trillion", "peridot"),
                          ("radiant", "moissanite"), ("cushion", "garnet"),
                          ("emerald", "zircon"), ("old-european", "smoky-quartz")):
        add("Cuts and materials", f"{cut}-{material}", f"{cut.title()} · {material}",
            cut=cut, material=material, light="soft-window", background="light")
    return rows


def gallery(output, report):
    sections = []
    explanations = {
        "Lighting": "Matched geometry, source spectrum, camera and exposure. Dark field redirects an annular source through the gem against a black central field.",
        "Filters": "The same ruby and soft-window rig at fixed exposure. The source polarizer transmits half the incident unpolarized power; the camera analyzer then selects its own channel. No brightness compensation is applied.",
        "Crystal transport": "Matched calcite geometry under dark field. Vertical means optic-axis yaw/elevation 0°/90°; tilted means 45°/25°. Separate o/e paths are summed incoherently. These are not thin-plate interference colours. The scalar and crystal integrators have different sampling streams.",
        "Cuts and materials": "Six new cut families plus four additional material examples, with a soft window and light surround. These catalogue images use scalar-index transport. Coloured absorption and several new dispersion curves are illustrative; see the material provenance document.",
    }
    for group in dict.fromkeys(row["group"] for row in report["renders"]):
        cards = []
        for row in report["renders"]:
            if row["group"] != group:
                continue
            encoded = base64.b64encode((output / row["png"]).read_bytes()).decode("ascii")
            title = html.escape(row["title"])
            model = "Uniaxial CPU" if row["settings"]["birefringence"] == "uniaxial" else "Isotropic CPU"
            stats = row["statistics"]
            cards.append(f'<figure><img src="data:image/png;base64,{encoded}" alt="{title}" loading="lazy">'
                         f'<figcaption><strong>{title}</strong><span>{model} · double · {stats["seconds"]:.3f} s</span>'
                         f'<span>{stats["medium_errors"]} medium errors · {stats["depth_terminated"]} depth terminations</span>'
                         '</figcaption></figure>')
        sections.append(f'<section><h2>{html.escape(group)}</h2><p>{explanations[group]}</p><div class="grid">'
                        + ''.join(cards) + '</div></section>')
    common = report["common_settings"]
    document = f'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>GemTrace v0.5 — lighting and crystal studies</title>
<style>
:root{{color-scheme:dark}}*{{box-sizing:border-box}}body{{margin:0;background:#111613;color:#edf1e9;font:15px/1.6 system-ui,sans-serif}}
main{{max-width:1300px;margin:auto;padding:32px}}header{{padding:12px 0 24px;border-bottom:1px solid #3e5045}}h1{{font-size:32px;letter-spacing:-.6px;margin:0 0 12px}}
h2{{font-size:23px;margin:32px 0 8px}}p{{max-width:92ch;color:#c2cfc2}}.tag{{font-size:12px;color:#b1cfab;text-transform:uppercase;letter-spacing:1px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px;margin:20px 0 28px}}figure{{margin:0;border:1px solid #38473c;background:#1a221d;border-radius:8px;overflow:hidden}}
img{{display:block;width:100%;height:auto}}figcaption{{padding:14px}}strong,span{{display:block}}span{{font-size:12px;color:#b1c1b2}}details{{border-top:1px solid #38473c;padding:20px 0}}pre{{white-space:pre-wrap;font-size:12px}}
@media(max-width:560px){{main{{padding:18px}}h1{{font-size:26px}}.grid{{grid-template-columns:1fr}}}}
</style><main><header><div class="tag">GemTrace v0.5 · actual renderer output</div><h1>Light, filters and crystal paths</h1>
<p>{common['width']} × {common['height']} pixels · {common['spp']} spectral paths/pixel · D65 · fixed exposure 0.
These PNGs come directly from the C++ renderer, with no denoising, compositing or colour edits.
Residual coloured speckle is finite sampling; stable coloured structure can also arise from dispersion.</p></header>
{''.join(sections)}
<details><summary>Settings and provenance</summary><pre>{html.escape(json.dumps(report, indent=2))}</pre></details>
<p>The accompanying archive contains every PNG, raw linear PFM, settings JSON, execution log and this self-contained gallery.
Render times identify these CPU runs only; they are not CPU/GPU benchmarks.
These examples omit pleochroism. The experimental crystal mode excludes coherent recombination, bulk interference, biaxial crystals and optical activity.</p></main></html>'''
    (output / "GemTrace-v0.30.0-comparison.html").write_text(document, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=ROOT / "build/gemtrace")
    parser.add_argument("--size", type=int, default=256)
    parser.add_argument("--spp", type=int, default=512)
    parser.add_argument("--threads", type=int, default=0)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--group", choices=("all", "lighting", "filters", "crystal", "catalogue"), default="all")
    args = parser.parse_args()
    if not 16 <= args.size <= 1536 or not 1 <= args.spp <= 16384 or not 0 <= args.threads <= 128:
        parser.error("Use size 16–1536, spp 1–16384 and threads 0–128.")
    binary = args.binary.expanduser().resolve()
    if not binary.is_file():
        parser.error(f"Renderer does not exist: {binary}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S-%fZ")
    output = (args.output or ROOT / "renders" / f"v05-examples-{stamp}").expanduser().resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error("Output directory must be new or empty; existing results are preserved.")
    output.mkdir(parents=True, exist_ok=True)
    common = {"backend": "cpu", "precision": "double", "device": "auto",
              "width": args.size, "height": args.size, "spp": args.spp, "threads": args.threads,
              "seed": 42, "max-depth": 192, "diameter": 6.5, "yaw": 25, "elevation": 35,
              "fov": 30, "exposure": 0, "mode": "beauty", "illuminant": "d65", "background": "dark",
              "light-size": 1, "light-fill": 1, "light-rotation": 0, "light-softness": "auto",
              "polarization": "on", "source-polarizer": "none", "analyzer": "none",
              "birefringence": "off", "optic-axis-yaw": 0, "optic-axis-elevation": 90,
              "dispersion-scale": 1, "absorption-scale": 1}
    report = {"version": "0.30.0", "status": "running", "created_utc": stamp,
              "binary": str(binary), "binary_sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
              "common_settings": common, "renders": []}
    report_path = output / "comparison.json"
    selected = {"lighting": "Lighting", "filters": "Filters", "crystal": "Crystal transport",
                "catalogue": "Cuts and materials"}.get(args.group)
    try:
        for case in cases():
            if selected and case["group"] != selected:
                continue
            settings = common | case["settings"]
            png = output / (case["stem"] + ".png")
            log = png.with_suffix(".log")
            command = [str(binary), "render"]
            for key, value in settings.items():
                command += ["--" + key, str(value)]
            command += ["--linear", "--output", str(png)]
            print(f"Rendering {case['title']}: {args.size}×{args.size}, {args.spp} spp", flush=True)
            with log.open("x", encoding="utf-8") as stream:
                stream.write(shlex.join(command) + "\n\n"); stream.flush()
                result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(render_failure_message(f"Renderer returned {result.returncode}", log))
            meta = json.loads(png.with_suffix(".json").read_text())
            stats, actual = meta["statistics"], meta["render"]
            if meta["version"] != "0.30.0" or meta["compute"]["backend"] != "cpu" or meta["compute"]["precision"] != "double":
                raise RuntimeError("This example suite requires actual v0.30.0 CPU double output.")
            for key in ("width", "height", "spp", "light", "birefringence", "background", "exposure", "seed"):
                if actual[key] != settings[key]:
                    raise RuntimeError(f"Renderer did not use requested {key}.")
            for key, actual_key in (("source-polarizer", "source_polarizer"), ("analyzer", "analyzer")):
                expected = None if settings[key] == "none" else float(settings[key])
                if actual[actual_key] != expected:
                    raise RuntimeError(f"Renderer did not use requested {key}.")
            if meta["cut"] != settings["cut"] or meta["material"] != settings["material"]:
                raise RuntimeError("Renderer did not use requested cut/material.")
            expected = args.size * args.size * args.spp
            if stats["paths"] != expected or sum(stats[key] for key in TERMINATIONS) != expected:
                raise RuntimeError("Incomplete terminal path accounting.")
            if stats["medium_errors"] or stats["depth_terminated"] or stats["primary_hits"] < expected // 10:
                raise RuntimeError("Medium/depth errors or insufficient gemstone coverage.")
            if settings["birefringence"] == "uniaxial" and (not stats["crystal_ordinary_segments"] or not stats["crystal_extraordinary_segments"]):
                raise RuntimeError("Crystal example did not exercise both eigenmodes.")
            linear = read_pfm(png.with_suffix(".pfm"), expected_size=(args.size, args.size))
            if png.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
                raise RuntimeError("Invalid PNG signature.")
            row = case | {"settings": settings, "png": png.name, "statistics": stats,
                          "command": command, "linear_mean_y": linear.mean_y,
                          "sha256": {extension: hashlib.sha256(png.with_suffix(extension).read_bytes()).hexdigest()
                                     for extension in (".png", ".pfm", ".json")}}
            report["renders"].append(row)
            report_path.write_text(json.dumps(report, indent=2) + "\n")
            print(f"  CPU/double {stats['seconds']:.3f} s; 0 medium errors, 0 depth terminations", flush=True)
        report["status"] = "complete"
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        gallery(output, report)
        print(f"Gallery: {output / 'GemTrace-v0.30.0-comparison.html'}")
        return 0
    except KeyboardInterrupt:
        report["status"] = "interrupted"
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        print(f"Interrupted; partial outputs retained at {output}", file=sys.stderr)
        return 130
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        report["status"] = "failed"; report["error"] = str(error)
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        print(f"Examples stopped: {error}\nPartial outputs retained at {output}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
