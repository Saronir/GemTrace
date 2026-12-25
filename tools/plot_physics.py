#!/usr/bin/env python3
"""Arrange actual v0.2 renders and validate their linear output.

Optional dependencies: NumPy and Matplotlib. No image enhancement is applied.
Degree maps use linear PFM values on a fixed 0–1 scale, without an sRGB transfer.
"""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path

from render_physics import SCENES


def read_pfm(path):
    import numpy as np
    with path.open("rb") as stream:
        if stream.readline().strip() != b"PF":
            raise ValueError(f"Expected RGB PFM: {path}")
        width, height = map(int, stream.readline().split())
        scale = float(stream.readline())
        dtype = "<f4" if scale < 0 else ">f4"
        pixels = np.frombuffer(stream.read(), dtype=dtype)
    if pixels.size != width * height * 3 or not np.isfinite(pixels).all():
        raise ValueError(f"Invalid PFM content: {path}")
    return np.flipud(pixels.reshape(height, width, 3)).astype(np.float64) * abs(scale)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("renders/v0.2"))
    parser.add_argument("--output", type=Path, default=Path("renders"))
    args = parser.parse_args()
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.image as mpimg

    args.output.mkdir(parents=True, exist_ok=True)
    metadata, linear = {}, {}
    rows = []
    for stem, title, *_ in SCENES:
        path = args.input / stem
        meta = json.loads(path.with_suffix(".json").read_text())
        pixels = read_pfm(path.with_suffix(".pfm"))
        stat = meta["statistics"]
        total = sum(stat[key] for key in ("escaped", "roulette_terminated", "depth_terminated", "absorbed_underflow", "medium_errors"))
        if total != stat["paths"] or stat["medium_errors"]:
            raise ValueError(f"Inconsistent path accounting: {stem}")
        if meta["render"]["mode"] in ("dolp", "docp") and (pixels.min() < 0 or pixels.max() > 1 + 1e-6):
            raise ValueError(f"Invalid polarization degree: {stem}")
        metadata[stem], linear[stem] = meta, pixels
        rows.append(dict(scene=stem, version=meta["version"], mode=meta["render"]["mode"],
                         seconds=stat["seconds"], paths=stat["paths"],
                         depth_terminated=stat["depth_terminated"], medium_errors=stat["medium_errors"],
                         mean_linear_Y=float((pixels @ np.array([.2126729,.7151522,.0721750])).mean())))
    total_image = linear[SCENES[0][0]]
    analyzer_sum = linear[SCENES[1][0]] + linear[SCENES[2][0]]
    error = float(np.max(np.abs(total_image - analyzer_sum)))
    tolerance = 2e-6 * max(1.0, float(np.max(np.abs(total_image))))
    if error > tolerance:
        raise ValueError(f"Orthogonal analyzer sum disagrees: {error} > {tolerance}")

    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": "#f1ece3", "axes.titlecolor": "#f1ece3"})
    fig, axes = plt.subplots(2, 3, figsize=(12, 10), dpi=160, facecolor="#202428")
    fig.subplots_adjust(left=.025, right=.975, top=.86, bottom=.11, wspace=.035, hspace=.25)
    fig.text(.035, .955, "GemTrace 0.2", fontsize=28, fontweight="bold")
    fig.text(.037, .915, "POLARIZATION THROUGH A FACETED DIAMOND", fontsize=11, color="#9ed7d1")
    for ax, (stem, title, *_rest) in zip(axes.flat, SCENES[:6]):
        if metadata[stem]["render"]["mode"] in ("dolp", "docp"):
            ax.imshow(linear[stem][..., 0], cmap="gray", vmin=0, vmax=1, interpolation="nearest")
        else:
            ax.imshow(mpimg.imread(args.input / (stem + ".png")))
        ax.set_axis_off()
        ax.set_title(title, fontsize=10.5, pad=9)
    settings = metadata[SCENES[0][0]]["render"]
    fig.text(.035, .064, f'{settings["width"]} × {settings["height"]}  ·  {settings["spp"]:,} paths/pixel  ·  CIE D65 softboxes  ·  fixed camera and exposure', fontsize=9)
    fig.text(.035, .041, "Beauty views: sRGB + luminance tone mapping. Degree maps: linear 0 (black) to 1 (white), before an analyzer.", fontsize=8, color="#c7c9c8")
    fig.text(.035, .021, "Direct C++ output; no denoising. Linear analyzer images add to the unfiltered image before display processing.", fontsize=8, color="#c7c9c8")
    fig.savefig(args.output / "GemTrace-v0.2-physics.png", facecolor=fig.get_facecolor())
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(12, 5.3), dpi=160, facecolor="#202428")
    fig.subplots_adjust(left=.025, right=.975, top=.75, bottom=.17, wspace=.035)
    fig.text(.035, .92, "Same stone, different source spectrum", fontsize=23, fontweight="bold")
    fig.text(.037, .855, "CIE STANDARD ILLUMINANTS  /  EMERALD-CUT SAPPHIRE MODEL", fontsize=10, color="#9ed7d1")
    for ax, (stem, title, *_rest) in zip(axes, SCENES[6:]):
        ax.imshow(mpimg.imread(args.input / (stem + ".png")))
        ax.set_axis_off()
        ax.set_title(title, fontsize=11, pad=9)
    fig.text(.035, .085, "Equal incident photopic brightness; identical geometry, source directions, camera, and exposure. Fixed D65 display conversion.", fontsize=8.5)
    fig.text(.035, .045, "Absorption is illustrative. Sapphire uses an isotropic ordinary index; crystal-axis birefringence and pleochroism are not included.", fontsize=8, color="#c7c9c8")
    fig.savefig(args.output / "GemTrace-v0.2-illuminants.png", facecolor=fig.get_facecolor())
    plt.close(fig)

    with (args.output / "v0.2-render-summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = dict(orthogonal_analyzer_max_linear_pfm_error=error,
                   paths=sum(row["paths"] for row in rows),
                   render_seconds=sum(row["seconds"] for row in rows),
                   depth_terminated=sum(row["depth_terminated"] for row in rows),
                   medium_errors=sum(row["medium_errors"] for row in rows))
    (args.output / "v0.2-comparison-validation.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
