"""Independent reduction of native XYZ images into nonlinear observables and stationary controls."""

import math
from io import StringIO

import numpy as np

from .engine import check

METRICS = ("brightness", "fire", "motion", "extinction")
# Engineering differences on the normalized response scales. No perceptual significance is implied.
MARGINS = {"brightness": 0.01, "fire": 0.0005, "motion": 0.005, "extinction": 0.005}


def robust(v):
    return float(0.75 * np.mean(v) + 0.25 * np.min(v))


def fire(a, b):
    """Min-Y weighted CIE 1976 distance. Both inputs are arrays of linear tristimuli."""

    def uv(x):
        den = x[:, 0] + 15 * x[:, 1] + 3 * x[:, 2]
        return np.divide(
            x[:, :2] * [4.0, 9.0],
            den[:, None],
            out=np.zeros_like(x[:, :2], dtype=float),
            where=den[:, None] > 1e-12,
        )

    w = np.maximum(0, np.minimum(a[:, 1], b[:, 1]))
    if not w.sum():
        return 0.0
    return float(w @ np.linalg.norm(uv(a) - uv(b), axis=1) / w.sum())


def change(a, b):
    """Facet vectors contain one fixed pixel count and one mean Y per physical face."""
    na, ya = a
    nb, yb = b
    w = np.minimum(na, nb)
    check(np.any(w > 0), "No matched facets")
    light = w @ (ya + yb)
    return float((w @ np.abs(ya - yb)) / light) if light else 0.0


def summarize_views(views):
    return {
        "brightness": float(np.mean([v["brightness"] for v in views])),
        "fire": robust([v["fire"] for v in views]),
        "motion": robust([v["motion"] for v in views[1:]]),
        "extinction": float(np.mean([v["extinction"] for v in views])),
    }


def decode(text):
    expected = "pane,pixel,facet,X,Y,Z,X0,Y0,Z0"
    check(text.split("\n", 1)[0] == expected, "Signal layout mismatch")
    a = np.loadtxt(StringIO(text), delimiter=",", skiprows=1, ndmin=2)
    check(a.shape[1] == 9 and np.isfinite(a).all(), "Linear record corrupted")
    labels = a[:, :3].astype(np.int64)
    check((labels >= 0).all() and np.array_equal(a[:, :3], labels), "Invalid pixel or facet ID")
    return labels, a[:, 3:].copy()


class Arc:
    def __init__(self, labels, width, views=3):
        self.labels = labels
        self.facet_count = int(labels[:, 2].max()) + 1
        check(
            self.facet_count < 1024 and set(labels[:, 0]) == set(range(views)), "Invalid topology or arc"
        )
        self.panes = []
        for j in range(views):
            ids = np.flatnonzero(labels[:, 0] == j)
            pixels = labels[ids, 1]
            check(np.all(np.diff(pixels) > 0) and pixels.max() < width * width, "Invalid pixel ordering")
            facets = labels[ids, 2]
            self.panes.append((ids, facets, np.bincount(facets, minlength=self.facet_count)))

    def facets(self, j, x):
        ids, facets, n = self.panes[j]
        y = np.bincount(facets, weights=x[ids, 1], minlength=self.facet_count)
        return n, np.maximum(y / np.maximum(n, 1), 0.0)

    def evaluate(self, x, expected=None):
        rows = []
        for j, (ids, _, _) in enumerate(self.panes):
            y = np.maximum(x[ids, 1], 0.0)
            mean = float(y.mean())
            row = {
                "brightness": mean,
                "fire": fire(x[ids, :3], x[ids, 3:]),
                "extinction": float(np.mean(y <= 0.1 * mean)),
            }
            if j:
                row["motion"] = change(self.facets(j - 1, x), self.facets(j, x))
            if expected is not None:
                for k, val in row.items():
                    check(
                        math.isclose(val, expected[j][k], abs_tol=2e-12, rel_tol=2e-11),
                        f"XYZ reconstruction failed for pane {j} {k}",
                    )
                if j:
                    check(
                        int(np.sum((self.panes[j - 1][2] > 0) & (self.panes[j][2] > 0)))
                        == expected[j]["matched_facets"],
                        "Facet coverage mismatch",
                    )
            rows.append(row)
        return summarize_views(rows), rows

    def null(self, x, z):
        """A stationary repeated exposure at each of the three individual poses."""
        same = [change(self.facets(j, x), self.facets(j, z)) for j in range(3)]
        chroma = [fire(x[ids, :3], z[ids, :3]) for ids, _, _ in self.panes]
        return {
            "stationary": float(np.mean(same)),
            "center": same[1],
            "stationary_minus8": same[0],
            "stationary_plus8": same[2],
            "null_fire": robust(chroma),
            "rocked": robust([change(self.facets(j, x), self.facets(j + 1, z)) for j in range(2)]),
        }


def slope(x, y):
    """Apparent decay exponent in y ~ C n**(-p), undefined for zero dispersion."""
    if not np.all(np.isfinite(y)) or np.any(np.asarray(y) <= 0):
        return None
    log = np.log(np.asarray(x, dtype=float))
    center = log - log.mean()
    return -float(center @ np.log(y) / (center @ center))


def statistics(a, b):
    """Variance of A, plus conditional wavelength variance using shared transport seeds."""
    wavelength_var = float(np.mean((a - b) ** 2) / 2)
    total = float(np.var(a, ddof=1))
    return {
        "mean": float(a.mean()),
        "sd": math.sqrt(total),
        "se": math.sqrt(total / len(a)),
        "wavelength_sd": math.sqrt(wavelength_var),
        "wavelength_fraction": wavelength_var / total if total else None,
        "between_variance": float(np.var((a + b) / 2, ddof=1) - wavelength_var / 2),
    }
