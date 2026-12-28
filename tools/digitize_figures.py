#!/usr/bin/env python3
"""Sample the original GIA traces. Optional, requires numpy, Pillow and four 144 dpi page rasters."""

import argparse
import csv
from pathlib import Path

# Panel, PDF page (1-based), crop origin, horizontal ticks, vertical ticks, sample positions.
# Coordinates are in crop pixels with y increasing down the page. Use intermediate ticks
# on irregular axes. Exclude labels and spines from the colour search.
PANELS = [
    (
        "4",
        14,
        (133, 519),
        [(5, 107), (45, 415)],
        [(0.32, 48), (0.23, 386), (0.22, 419)],
        [6, 8, 10, 12, 13, 15, 18, 20, 22, 23, 24, 25, 26, 28, 30, 32, 34, 35, 36, 38, 40, 42, 43],
    ),
    (
        "5",
        15,
        (133, 513),
        [(38, 151), (43, 414)],
        [(0.282, 87.5), (0.274, 288.5)],
        [38, 38.5, 39, 39.5, 40, 40.25, 40.5, 40.7, 40.8, 41, 41.25, 41.5, 42, 42.5, 43],
    ),
    (
        "6",
        16,
        (636, 1071),
        [(50, 107.5), (55, 167), (60, 226.5), (65, 286), (70, 346), (75, 406.5)],
        [(0.28, 73.5), (0.26, 203.5)],
        [50, 52, 54, 55, 56, 57, 58, 60, 62, 64, 66, 68, 70, 72, 74],
    ),
    (
        "10A",
        14,
        (139, 159),
        [(10, 94), (45, 422)],
        [(4.5, 15), (1.5, 271)],
        [10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 38, 40, 42, 44, 45],
    ),
    (
        "10B",
        14,
        (139, 159),
        [(36, 548), (37, 583), (38, 622), (39, 661), (40, 702), (41, 739), (42, 779), (43, 818), (44, 856)],
        [(4, 15), (1.5, 241)],
        [36, 36.5, 37, 37.5, 38, 38.5, 39, 39.5, 40, 40.5, 41, 41.5, 42, 42.5, 43, 43.5, 44],
    ),
    ("10E", 14, (139, 159), [(45, 94), (95, 431)], [(4, 634), (2.4, 832)], range(45, 96, 5)),
    ("10G", 14, (139, 159), [(0, 548), (20, 885)], [(3.7, 972.5), (2.7, 1178.5)], [0, 2, 5, 10, 15, 20]),
]


def extract(directory):
    import numpy as np
    from PIL import Image

    for panel, page, (dx, dy), x_ticks, y_ticks, points in PANELS:
        wlr = not panel.startswith("10")
        path = directory / f"GIA-{1998 if wlr else 2001}-p{page}.jpg"
        pixels = np.asarray(Image.open(path).convert("RGB"), dtype=float)[dy:, dx:, :]
        start, end = {"4": (51, 417), "5": (40, 330), "6": (49, 228)}.get(
            panel, (int(y_ticks[0][1]), int(y_ticks[-1][1]))
        )
        for x in points:
            u = np.interp(x, *zip(*x_ticks))
            if not wlr:
                u = max(u, x_ticks[0][1] + 2)
            r, g, b = pixels[start:end, round(u)].T
            # The WLR trace is darker than its beige ground. The DCLR trace
            # is blue against white. Average the nearby antialiased pixels.
            ink = np.maximum(0, (207 - 0.5 * (r + g)) if wlr else (b - r - 12))
            if ink.max() < 5:
                raise ValueError(f"No trace at {panel} x={x}")
            y = np.arange(len(ink))
            v = start + np.average(y, weights=ink * (abs(y - ink.argmax()) <= 4))
            (a, ya), (b, yb) = y_ticks[-2:] if v > y_ticks[1][1] else y_ticks[:2]
            value = a + (b - a) * (v - ya) / (yb - ya)
            yield panel, x, round(u + dx), round(v + dy, 2), round(value, 5 if wlr else 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["panel", "x", "page_x_px", "page_y_px", "trace"])
        writer.writerows(extract(args.directory))


if __name__ == "__main__":
    main()
