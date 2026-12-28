#!/usr/bin/env python3
"""Score categorical Fig. 9, 19 and 42–44 maps from Sasián et al. (2007).

Use 144 dpi page rasters; the numerical analysis is invariant to model
resolution. No rotations, local warping or best-fit registration.
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from reproduce import write_csv

# Printed disk centres and radii in page pixels, measured at the outside
# edge. Compare a 98% radius disk to avoid the antialiased outline.
FIGURES = {
    "9": (4, 323, 274, 149, "tolkowsky-paper-3", "aset"),
    "19a": (7, 710, 1249, 90.5, "tolkowsky-paper-3", "forward"),
    "19b": (7, 913, 1249, 90.5, "tolkowsky-paper-3", "reverse"),
    "42": (16, 850, 1286, 144.5, "fig-old-paper-0", "aset"),
    "43": (17, 323, 268, 144.5, "fig-modern-paper-0", "aset"),
    "44": (17, 850, 268, 144.5, "fig-thin-paper-0", "aset"),
}
ASET = [(225, 34, 34), (43, 74, 153), (130, 179, 64), (73, 73, 73)]
FIRE = [(108, 14, 15), (210, 46, 37), (244, 151, 30), (230, 227, 24), (75, 73, 74)]
LABELS = {"aset": ["middle", "high", "low", "leakage"], "fire": ["0–2", "2–4.2", "4.2–6.4", ">6.4", "masked"]}
# Match lossless GemTrace PNG categories exactly. Keep black exterior separate.
MODEL_ASET = [(255, 0, 0), (0, 0, 255), (0, 255, 0), (97, 97, 97)]
MODEL_FIRE = [(144, 58, 16), (236, 108, 22), (255, 181, 85), (255, 249, 80), (0, 0, 0)]


def load(path):
    return np.asarray(Image.open(path).convert("RGB"), dtype=float)


def classify(data, palette):
    dist = np.stack([np.sum((data - c) ** 2, axis=2) for c in palette], axis=2)
    return np.argmin(dist, axis=2), np.sqrt(np.min(dist, axis=2))


def categories(folder, stem, layer):
    bands, dist = classify(load(folder / f"{stem}-aset.png"), MODEL_ASET + [(0, 0, 0)])
    if dist.max() != 0:
        raise ValueError("Unexpected ASET palette")
    if layer == "aset":
        return np.where(bands == 4, -1, bands)
    spread, dist = classify(load(folder / f"{stem}-{layer}.png"), MODEL_FIRE)
    if dist.max() != 0:
        raise ValueError("Unexpected dispersion palette")
    # Fig. 19 grey includes both low and obscured directions.
    return np.where(bands == 4, -1, np.where(bands == 0, spread, 4))


def compare(pages, folder, key):
    page, cx, cy, r, stem, layer = FIGURES[key]
    palette = ASET if layer == "aset" else FIRE
    d = int(np.ceil(r))
    image = load(pages / f"Sasian-p{page}.jpg")[cy - d : cy + d + 1, cx - d : cx + d + 1]
    paper, error = classify(image, palette)
    model = categories(folder, stem, layer)
    y, x = np.mgrid[-d : d + 1, -d : d + 1] / r

    def project(u):
        return np.clip(np.floor((0.5 + u / 2.08) * len(model)).astype(int), 0, len(model) - 1)

    matched = model[project(y), project(x)]
    inside = (x * x + y * y <= 0.98**2) & (matched >= 0)
    # Report the unfiltered and high-confidence results separately. Threshold
    # is Euclidean RGB distance. Facet outlines in Figs 42–44 mix ink colours.
    clean = inside & (error <= 60)
    agreement = paper == matched
    result = dict(
        figure=key,
        disk_pixels=int(inside.sum()),
        retained_pixels=int(clean.sum()),
        retained=clean.sum() / inside.sum(),
        all_agreement=agreement[inside].mean(),
        clean_agreement=agreement[clean].mean(),
    )
    # Test registration uncertainty without choosing the best offset.
    # Keep the printed footprint fixed. Sample the model one source pixel
    # either side of the nominal centre on both axes.
    offsets = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            shifted = model[project(y + dy / r), project(x + dx / r)]
            common = inside & (shifted >= 0)
            offsets.append((paper[common] == shifted[common]).mean())
    result["shift_min"], result["shift_max"] = min(offsets), max(offsets)
    if layer != "aset":
        visible = inside & (paper != 4) & (matched != 4)
        result["joint_visible_fraction"] = visible.sum() / inside.sum()
        result["joint_visible_agreement"] = agreement[visible].mean()
    else:
        result["joint_visible_fraction"] = result["joint_visible_agreement"] = None
    bins = [
        dict(
            figure=key,
            band=label,
            paper=(paper[inside] == i).mean(),
            model=(matched[inside] == i).mean(),
            difference_pp=100 * ((matched[inside] == i).mean() - (paper[inside] == i).mean()),
        )
        for i, label in enumerate(LABELS["aset" if layer == "aset" else "fire"])
    ]
    return result, bins, np.where(inside, np.where(clean, agreement.astype(int), 2), -1)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pages", type=Path, required=True)
    cli.add_argument("--papers", type=Path, default=Path("results/papers"))
    cli.add_argument("--output", type=Path, default=Path("results/figures"))
    args = cli.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    scores, areas = [], []
    for key in FIGURES:
        row, bins, _ = compare(args.pages, args.papers, key)
        scores.append(row)
        areas.extend(bins)
    write_csv(args.output / "agreement.csv", scores)
    write_csv(args.output / "map-bands.csv", areas)


if __name__ == "__main__":
    main()
