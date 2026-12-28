"""Optional extraction of measured profiles and points from Reinitz et al. (2001).

Use 144 dpi uncropped GIA pages 12 and 21 and Sasián page 20. No journal rasters are needed for replay.
"""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from reproduce import write_csv
from scipy.ndimage import gaussian_filter, maximum_filter

# Relative to the fixed crop (132,106). Visual girdles, in pixel centres.
DISKS = [
    (75, 118, 42),
    (191, 117, 42),
    (305, 118, 41),
    (419, 114, 42),
    (544, 114, 44),
    (661, 114, 43),
    (776, 114, 43),
    (887, 114, 39),
    (108, 289, 45),
    (229, 285, 44),
    (352, 283, 44),
    (473, 283, 44),
    (598, 285, 42),
    (722, 285, 43),
    (862, 281, 46),
    (104, 448, 49),
    (231, 448, 50),
    (361, 456, 46),
    (482, 450, 48),
    (604, 452, 45),
    (725, 446, 49),
    (856, 449, 50),
    (151, 638, 48),
    (274, 634, 46),
    (404, 636, 51),
    (543, 634, 50),
    (674, 639, 41),
    (810, 633, 47),
]


def profiles(image):
    a = image[106:822, 132:1092] / 255.0
    y = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4) @ [0.2126, 0.7152, 0.0722]
    rows = []
    for number, (cx, cy, r) in zip([*range(1, 28), 29], DISKS, strict=True):
        tile = y[cy - 55 : cy + 56, cx - 55 : cx + 56]
        v, u = np.indices(tile.shape) - 55
        for dx, dy, dr in [(0, 0, 0), (-2, 0, 0), (2, 0, 0), (0, -2, 0), (0, 2, 0), (0, 0, -2), (0, 0, 2)]:
            bins = np.floor(10 * np.hypot(u - dx, v - dy) / (r + dr))
            rows.append(
                dict(
                    stone=f"RD{number:02}",
                    x=cx + dx,
                    y=cy + dy,
                    radius=r + dr,
                    dx=dx,
                    dy=dy,
                    dr=dr,
                    **{f"ring{j}": round(float(tile[bins == j].mean()), 8) for j in range(9)},
                )
            )
    return rows


def flares(image):
    # Common centre is the source aperture. Fold the lower drawing upwards.
    crop = image[96:456, 636:1092]
    rows = []
    for label, panel, threshold in (("photo", crop[:180], 7), ("diagram", 255.0 - crop[180:][::-1], 22)):
        light = gaussian_filter(panel.mean(axis=2), 1.1)
        y, x = np.where((maximum_filter(light, size=7) == light) & (light > threshold))
        mask = (x > 5) & (y > 4) & (x < 449) & (y < 175) & (np.hypot(x - 227, y - 179) > 14)
        for i, j in zip(x[mask], y[mask]):
            rows.append({"panel": label, "x": i - 227, "y": 179 - j, "peak": round(float(light[j, i]), 4)})
    return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pages", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    for page, name, extract in [(21, "plate", profiles), (12, "flares", flares)]:
        img = Image.open(args.pages / f"GIA-2001-p{page}.jpg").convert("RGB")
        if img.size != (1224, 1584):
            raise ValueError("Expected a full 144 dpi letter page")
        write_csv(args.out / f"gia-{name}.csv", extract(np.asarray(img, dtype=float)))
    from compare_photos import saturation

    image = np.asarray(Image.open(args.pages / "Sasian-p20.jpg").convert("RGB"), float)
    if image.shape != (1584, 1224, 3):
        raise ValueError("Expected the full Sasián page 20")
    write_csv(
        args.out / "sasian-aperture.csv",
        [
            {"stop": 10 * (i + 1), "saturation": saturation(image, x, 175.5, 50.5 * 0.9)}
            for i, x in enumerate((357, 471, 585, 699))
        ],
    )
