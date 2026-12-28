#!/usr/bin/env python3
"""Exploratory checks against Sasián et al. Figs. 48 and 50. Use 144 dpi page images."""

import argparse
import csv
import json
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image
import figure_maps as fm
from reproduce import write_csv


def check_aset(args):
    # The left print renders low angles yellow, the right panel green.
    # Palette order is middle, high, low and dark. No confidence filter.
    page = fm.load(args.pages / "Sasian-p19.jpg")
    photo = page[1179:1411, 332:564]
    sim = page[1180:1412, 609:841]
    observed, _ = fm.classify(photo, [(197, 64, 45), (52, 82, 150), (218, 188, 54), (25, 25, 25)])
    target, _ = fm.classify(sim, [(230, 39, 73), (62, 60, 144), (112, 165, 56), (18, 14, 25)])
    y, x = (np.indices(target.shape) + 0.5 - 116) / 116
    inside = np.hypot(x, y) <= 0.95

    def project(data, degrees, dx=0, dy=0):
        a = np.radians(degrees)
        u, v = x + dx / 116, y + dy / 116

        def index(pos):
            return np.clip(((pos / 2.08 + 0.5) * len(data)).astype(int), 0, len(data) - 1)

        return data[index(v * np.cos(a) + u * np.sin(a)), index(u * np.cos(a) - v * np.sin(a))]

    # Select a surrogate only on the printed simulation (48b), without
    # using the photograph (48a) for selection or angular registration.
    options = []
    for j in range(15):
        for i in range(26):
            grid = fm.categories(args.papers, f"matrix/c{j}-p{i}-paper-0", "aset")
            for angle in (0, 22.5):
                match = (project(grid, angle)[inside] == target[inside]).mean()
                options.append((match, j, i, angle))
    fit, j, i, angle = max(options)
    grid = fm.categories(args.papers, f"matrix/c{j}-p{i}-paper-0", "aset")
    prediction = project(grid, angle)
    assert np.all(prediction[inside] >= 0)
    shocks = [
        (project(grid, angle, dx, dy)[inside] == observed[inside]).mean()
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
    ]
    rows = []
    labels = fm.LABELS["aset"]
    for name, estimate in (
        ("gemtrace", prediction),
        ("48b", target),
        ("all_middle", np.zeros_like(prediction)),
    ):
        counts = np.bincount(observed[inside] * 4 + estimate[inside], minlength=16).reshape(4, 4)
        recalls = counts.diagonal() / counts.sum(axis=1)
        for k, label in enumerate(labels):
            rows.append(
                dict(
                    model=name,
                    observed=label,
                    **dict(zip(labels, counts[k])),
                    recall=recalls[k],
                    agreement=counts.trace() / counts.sum(),
                    macro_recall=recalls.mean(),
                )
            )
    write_csv(args.output / "aset.csv", rows)
    result = dict(
        published_match=fit,
        crown=24.5 + j,
        pavilion=round(38.5 + 0.2 * i, 1),
        rotation=angle,
        shift_min=min(shocks),
        shift_max=max(shocks),
        pixels=int(inside.sum()),
    )
    (args.output / "surrogate.json").write_text(json.dumps(result, indent=2) + "\n")
    for name, array in (("model", prediction), ("classified", observed), ("published", target)):
        image = np.asarray(fm.ASET, np.uint8)[array]
        image[~inside] = 255
        Image.fromarray(image).save(args.output / (name + ".png"))


def saturation(data, cx, cy, r):
    y, x = np.indices(data.shape[:2])
    rgb = data[np.hypot(x - cx, y - cy) < r]
    peak = rgb.max(axis=1)
    # Mean of HSV saturation weighted by value, in displayed RGB.
    return 1 - rgb.min(axis=1).sum() / peak.sum()


def check_apertures(args):
    photo = fm.load(args.pages / "Sasian-p20.jpg")
    rows = []
    for lens, samples in [(50, 64), (35, 64), (85, 64), (50, 128)]:
        stem = args.output / f"lens-{lens}-{samples}"
        if not args.read_only:
            subprocess.run(
                [
                    str(args.binary.resolve()),
                    "literature",
                    "--profile",
                    "sasian",
                    "--method",
                    "sasian",
                    "--width",
                    "96",
                    "--threads",
                    str(args.threads),
                    "--lens-mm",
                    str(lens),
                    "--pupil-samples",
                    str(samples),
                    "--output",
                    str(stem) + ".json",
                ],
                check=True,
            )
        study = json.loads(stem.with_suffix(".json").read_text())["literature"]["aperture"]
        assert (study["samples"], study["lens_mm"], study["width"]) == (samples, lens, 96)
        for num, stop in enumerate(study["stops"]):
            model = fm.load(f"{stem}-f{stop}.png")
            for radius in (0.8, 0.9, 0.95):
                obs = saturation(photo, (357, 471, 585, 699)[num], 175.5, 50.5 * radius)
                pred = saturation(model, 47.5, 47.5, 96 / 2.08 * radius)
                rows.append(
                    dict(
                        lens=lens,
                        samples=samples,
                        stop=stop,
                        radius=radius,
                        photo=obs,
                        model=pred,
                        difference=pred - obs,
                    )
                )
    write_csv(args.output / "aperture.csv", rows)


# Stone order per GIA Fig. 1, clockwise from the top, then the central pair.
# (x,y,r) in a 960 x 520 crop starting at (132,96), measured to the girdle.
DIAMONDS = {
    "RD13": ((294.5, 86, 28), (778, 81, 28.5)),
    "RD01": ((334.5, 144, 29), (820, 140, 29.5)),
    "RD06": ((417, 288, 31), (904, 289, 32)),
    "RD10": ((368.5, 385, 32), (855, 389, 33)),
    "RD25": ((141, 381, 34), (620, 387, 35)),
    "RD27": ((79, 426, 28), (556, 431, 29)),
    "RD24": ((65.5, 253, 29.5), (542, 253, 30.5)),
    "RD23": ((140.5, 112, 29.5), (620, 107, 30)),
    "RD19": ((200, 207, 32.5), (680, 205, 33)),
    "RD21": ((246.5, 266, 33), (728, 266, 33)),
}


def check_gia(args):
    # Rank tests avoid any fitted camera scale or absolute transfer claim.
    with (args.stones / "comparison.csv").open() as f:
        scores = {row["stone"]: row for row in csv.DictReader(f)}
    image = fm.load(args.pages / "GIA-2001-p2.jpg")[96:616, 132:1092]
    rows = []
    for stone, (diffuse, spot) in DIAMONDS.items():
        for r in (0.8, 0.9, 0.95):
            result = {k: float(v) for k, v in scores[stone].items() if k != "stone"}
            for label, (x, y, radius) in [("diffuse", diffuse), ("spot", spot)]:
                cy, cx = np.indices(image.shape[:2])
                pixels = image[np.hypot(cx - x, cy - y) < radius * r] / 255
                linear = np.where(pixels <= 0.04045, pixels / 12.92, ((pixels + 0.055) / 1.055) ** 2.4)
                result[label + "_y"] = float((linear @ np.array([0.2126, 0.7152, 0.0722])).mean())
                result[label + "_s"] = saturation(image, x, y, radius * r)
            rows.append(dict(stone=stone, radius=r, **result))
    write_csv(args.output / "gia-photos.csv", rows)
    # Ensure the viewer fixture is reproducible for this source rendition.
    fixture = Path(__file__).parent / "reference" / "gia-photos.csv"
    with fixture.open() as f:
        expected = {row["id"]: row for row in csv.DictReader(f)}
    for row in rows:
        if row["radius"] == 0.9:
            for metric in ("diffuse_y", "spot_s"):
                if abs(row[metric] - float(expected[row["stone"]][metric])) > 0.00001:
                    print(f"Raster differs from the viewer fixture for {row['stone']} {metric}")

    def ranks(a):
        return np.array([np.sum(a < x) + 0.5 * np.sum(a == x) for x in a])

    stats = []
    for r in (0.8, 0.9, 0.95):
        rs = [row for row in rows if row["radius"] == r]
        for pred, measure in [
            ("model_wlr", "diffuse_y"),
            ("wlr", "diffuse_y"),
            ("model_dclr", "spot_s"),
            ("legacy_dclr", "spot_s"),
            ("dclr", "spot_s"),
            ("model_wlr", "spot_y"),
            ("model_dclr", "diffuse_s"),
        ]:
            x, y = np.array([(row[pred], row[measure]) for row in rs]).T

            def rho(x, y):
                return np.corrcoef(ranks(x), ranks(y))[0, 1]

            loo = [rho(np.delete(x, i), np.delete(y, i)) for i in range(len(x))]
            stats.append(
                dict(
                    radius=r,
                    predictor=pred,
                    measured=measure,
                    n=len(x),
                    spearman=rho(x, y),
                    pearson=np.corrcoef(x, y)[0, 1],
                    omit_min=min(loo),
                    omit_max=max(loo),
                )
            )
    write_csv(args.output / "gia-ranks.csv", stats)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    cli.add_argument("--pages", type=Path, required=True)
    cli.add_argument("--papers", type=Path, default=Path("results/papers"))
    cli.add_argument("--output", type=Path, default=Path("results/photo"))
    cli.add_argument("--stones", type=Path, default=Path("results/stones"))
    cli.add_argument("--read-only", action="store_true")
    cli.add_argument("--threads", type=int, default=3)
    args = cli.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    check_gia(args)
    check_aset(args)
    check_apertures(args)


if __name__ == "__main__":
    main()
