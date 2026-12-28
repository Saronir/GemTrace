"""Integrate a signed rocking trajectory, holding the motion baseline fixed."""

from math import fsum
from statistics import mean

from .engine import check

RESPONSES = ("brightness", "fire", "extinction", "motion")
MARGINS = {"brightness": 0.01, "fire": 0.0005, "motion": 0.005, "extinction": 0.005}


def integral(values):
    """Normalized composite trapezoidal rule on a uniform angular grid."""
    check(len(values) >= 2, "At least two samples are needed")
    return (fsum(values[1:-1]) + 0.5 * (values[0] + values[-1])) / (len(values) - 1)


def levels(n):
    check(n >= 3 and (n - 1) & (n - 2) == 0, "Use 2^k + 1 nested views")
    return [2**k + 1 for k in range(1, (n - 1).bit_length())]


def integrate(panes, change, views):
    """change(i,j) compares matched physical facets in two original frames."""
    n = len(panes)
    check(views in levels(n), "Angle grid is not nested")
    step = (n - 1) // (views - 1)
    ids = range(0, n, step)
    half = (n - 1) // 2
    fixed = [change(i, i + half) for i in ids if i <= half]
    moving = [change(i, i + step) for i in ids[:-1]]
    scores = {k: integral([panes[i][k] for i in ids]) for k in ("brightness", "fire", "extinction")}
    scores["motion"] = integral(fixed)
    scores["adjacent"] = mean(moving)
    return scores


def read_facets(text, n):
    """Standard-library reduction for the browser's local rerun."""
    import csv
    from io import StringIO

    result = [{} for _ in range(n)]
    for q in csv.DictReader(StringIO(text)):
        p = result[int(q["pane"])]
        key = int(q["facet"])
        count, y = p.get(key, (0, 0.0))
        p[key] = (count + 1, y + float(q["Y"]))
    check(all(result), "Missing facet signals")
    return [{k: (cnt, max(0.0, v / cnt)) for k, (cnt, v) in pane.items()} for pane in result]


def motion(a, b):
    numerator = denominator = 0.0
    common = a.keys() & b.keys()
    check(common, "No matched facets")
    for f in common:
        n, x = a[f]
        m, y = b[f]
        w = min(n, m)
        numerator += w * abs(x - y)
        denominator += w * (x + y)
    return numerator / denominator if denominator else 0.0
