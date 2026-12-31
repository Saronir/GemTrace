#!/usr/bin/env python3
"""Plot spectra alongside the six completed compare_axes.py renders (optional Matplotlib)."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

if __package__:
    from . import pleochroism
else:
    import pleochroism


def plot(folder, output):
    bg, white, muted, rule = "#111617", "#f4f5ef", "#b3bfbc", "#364343"
    cyan, gold = "#80dbea", "#ffbc78"
    fig = plt.figure(figsize=(12, 8.54), dpi=100, facecolor=bg)

    def label(x, y, msg, size, colour=white, **kwargs):
        fig.text(x / 1200, 1 - y / 854, msg, color=colour, fontsize=size, va="center", **kwargs)

    def line(y):
        fig.add_artist(plt.Line2D([.035, .965], [1 - y / 854] * 2, lw=.85, color=rule))

    def panel(x, y, w, h):
        return fig.add_axes([x / 1200, 1 - (y + h) / 854, w / 1200, h / 854], facecolor=bg)

    label(42, 34, "GEMTRACE     /     0.30.0", 10, "#c3da95", weight="bold")
    label(42, 78, "How crystal orientation changes colour", 24, weight="bold")
    label(42, 117, "The cut, camera, light and analyzer stay fixed as the crystal axis rotates.", 12, muted)
    line(145)
    label(42, 174, "Bulk transmission through 1 mm", 12, weight="bold")
    angles = (0, 45, 90)
    for col, (angle, name) in enumerate(zip(angles, ("Across", "Tilted", "Table normal"))):
        label(484 + 273 * col, 174, f"{name}  ·  {angle}°", 12, ha="center", weight="bold")

    sampling = None
    for row, (material, title, specimen) in enumerate((
            ("pink-sapphire", "Pink sapphire", "Synthetic Cr corundum"),
            ("tourmaline", "Tourmaline", "Rosina overgrowth"))):
        top = 199 + row * 284
        for col, angle in enumerate(angles):
            root = folder / f"{material}-{angle}"
            report = json.loads(root.with_suffix(".json").read_text(encoding="utf-8"))
            cfg = report["render"]
            if sampling is None:
                sampling = cfg["spp"]
            required = {"optic_axis_elevation_deg": angle, "optic_axis_yaw_deg": 90,
                        "illuminant": "d65", "analyzer": 0, "absorption_scale": 1,
                        "light": "light-tent", "spp": sampling, "elevation": 89, "yaw": 0}
            if (report["material"] != material or not report["crystal"]["pleochroism_active"]
                    or any(cfg[k] != v for k, v in required.items())):
                raise ValueError(f"Expected the matched orientation sweep at {root}")
            ax = panel(356 + 273 * col, top, 256, 256)
            ax.imshow(plt.imread(root.with_suffix(".png")), interpolation="nearest")
            ax.set_axis_off()
        width = report["geometry"]["width_mm"]
        label(42, top + 11, title, 15, weight="bold")
        label(42, top + 39, f"{specimen}  ·  {width:g} mm cut", 10, muted)
        knots = np.asarray(pleochroism.pairs(material))
        nm = np.linspace(380, 780, 401)
        ax = panel(89, top + 83, 228, 114)
        ax.set(xlim=(380, 780), ylim=(0, 100), xticks=(380, 480, 580, 680, 780),
               yticks=(0, 50, 100), yticklabels=("0%", "50%", "100%"))
        ax.tick_params(length=0, colors=muted, labelsize=9, pad=5)
        ax.spines[:].set_visible(False)
        ax.grid(axis="y", color=rule, linewidth=.8)
        for i, (colour, style) in enumerate(((cyan, "-"), (gold, "--"))):
            alpha = np.interp(nm, knots[:, 0], knots[:, i + 1])
            ax.plot(nm, 100 * np.exp(-alpha), style, color=colour, lw=1.8, clip_on=False)
        label(89, top + 244, "E ⊥ c", 11, cyan, weight="bold")
        label(163, top + 244, "E ∥ c", 11, gold, weight="bold")
        label(319, top + 244, "λ (nm)", 10, muted, ha="right")

    line(768)
    label(42, 797, f"Axis elevation at 90° yaw   ·   D65 light tent   ·   0° analyzer   ·   89° camera elevation   ·   {sampling} samples/pixel", 11)
    label(42, 827, "Digitized absorption from Shen et al. (2021), Fig. 4 and Altieri et al. (2023), Fig. 6d. Tourmaline uses constant proxy indices.", 9.7, muted)
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("results/axes"))
    parser.add_argument("--output", type=Path, default=Path("results/axes/comparison.png"))
    plot(**vars(parser.parse_args()))
