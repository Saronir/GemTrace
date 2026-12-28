"""Calibrate Fig. 9 coordinates on the printed simulation, test the measured dome.

Do not assign millimetres to journal pixels. Only the centre, rotation and
a common approximate camera scale are recoverable from this composite.
"""

import csv
import math

import camera
import numpy as np
from reproduce import write_csv
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist


def project(data, angle, scale, finite):
    if finite:
        points = data[:, [5, 7]] / 203.0
    else:
        v = data[:, [2, 4]]
        points = v * (
            np.arccos(np.clip(data[:, 3:4], -1, 1)) / np.maximum(np.linalg.norm(v, axis=1)[:, None], 1e-12)
        )
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    xy = points @ np.array([[c, s], [-s, c]]) * scale
    x, y = xy.T
    return xy[(abs(x) < 222) & (y >= 5) & (y <= 174) & (x * x + y * y > 14**2)][:100]


def assignment(a, b, r):
    # Highest cardinality before distance. One model peak cannot explain
    # multiple observations. Distant padding costs exceed any sum of inliers.
    d = cdist(a, b)
    i, j = linear_sum_assignment(np.where(d <= r, d, (len(a) + len(b) + 1) * r))
    keep = d[i, j] <= r
    return i[keep], j[keep], d[i[keep], j[keep]]


def agreement(a, b, r):
    i, _j, d = assignment(a, b, r)
    return {
        "observed": len(a),
        "predicted": len(b),
        "matched": len(i),
        "precision": len(i) / max(len(b), 1),
        "recall": len(i) / max(len(a), 1),
        "f1": 2 * len(i) / max(1, len(a) + len(b)),
        "mean_px": float(d.mean()) if len(i) else None,
    }


def zone(x, outer):
    return x[(np.linalg.norm(x, axis=1) >= 100) == outer]


def compare(spots, output):
    with (camera.ROOT / "gia-flares.csv").open() as f:
        rows = list(csv.DictReader(f))

    def peaks(k):
        return np.array([[float(r["x"]), float(r["y"])] for r in rows if r["panel"] == k])

    obs, draw = peaks("photo"), peaks("diagram")
    data = np.loadtxt(spots, delimiter=",", skiprows=1)
    if (
        data.shape[1] != 8
        or not np.isfinite(data).all()
        or not np.allclose(np.linalg.norm(data[:, 5:], axis=1), 203)
        or data[:, 1].max() <= 0
    ):
        raise ValueError("Wrong dome units or invalid rays")
    # Brightest 100 visible peaks. Ignore the central beam and grazing paths.
    data = data[(data[:, 3] > 0.01) & (data[:, 3] < 0.9995)]
    data = data[np.argsort(-data[:, 1], kind="stable")]
    # Unknown magnification. Register only against GIA's calculated lower half.
    options = []
    for scale in range(250, 651, 2):
        for angle in (0, 22.5):
            pred = project(data, angle, scale, False)
            a = agreement(draw, pred, 6)
            options.append((a["f1"], -(a["mean_px"] or 100), scale, angle))
    fit, _, scale, phase = max(options)
    # Camera roll estimated on the centre of the photograph only.
    choices = []
    for angle in np.arange(-22.5, 22.5, 0.25):
        pred = zone(project(data, angle, scale, True), False)
        a = agreement(zone(obs, False), pred, 8)
        choices.append((a["f1"], -(a["mean_px"] or 100), float(angle)))
    _, _, roll = max(choices)
    model = project(data, roll, scale, True)
    a, b = zone(obs, True), zone(model, True)
    sensitivity = []
    for angle in np.arange(-22.5, 22.5, 0.5):
        pred = zone(project(data, angle + roll, scale, True), True)
        sensitivity.append(dict(rotation=float(angle), **agreement(a, pred, 8)))
    write_csv(output / "rotations.csv", sensitivity)
    scores = [dict(radius=r, **agreement(a, b, r)) for r in (4, 6, 8, 10, 12)]
    write_csv(output / "matches.csv", scores)
    for row in scores:
        i, j, _ = assignment(a, b, row["radius"])
        row["pairs"] = np.column_stack((i, j)).tolist()
    registration = [
        {
            "scale": scale,
            "phase": phase,
            "diagram_f1": fit,
            "roll": roll,
            "rotation_mean": float(np.mean([r["f1"] for r in sensitivity])),
            "rotation_max": float(max(r["f1"] for r in sensitivity)),
        }
    ]
    write_csv(output / "registration.csv", registration)
    return {
        "dome": dict(
            **registration[0],
            observed=obs.tolist(),
            model=np.round(model, 4).tolist(),
            scores=scores,
            rotations=[r["f1"] for r in sensitivity],
        )
    }
