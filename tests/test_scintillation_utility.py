"""Utility robustness on exact, synthetic optical objectives."""

import unittest
from itertools import product
from math import fsum

from tools.research.design import utility
from tools.research.scintillation.utility import (
    EQUAL,
    WEIGHTS,
    activity,
    sensitivity,
    summarize,
)


def panel(names):
    return [
        dict(
            name=name,
            light=light,
            threshold=threshold,
            step=step,
            repeat=rep,
            frequency=0 if threshold > 1 else (1 if name == "A" else 2),
            area=0.1,
            intensity=2,
            duration=None,
            contrast=0.5,
        )
        for name, light, threshold, step, rep in product(
            names, ("studio", "office"), (1, 2), (0.5, 1), (0, 1)
        )
    ]


class TestSensitivity(unittest.TestCase):
    def test_grid_and_tie_credit(self):
        self.assertEqual(len(set(WEIGHTS)), 165)
        self.assertTrue(all(sum(w) == 1 and min(w) >= 0 for w in WEIGHTS))
        obj = dict.fromkeys("ABC", [0, 0, 0, 0])
        flashes = panel(obj)
        for cell in flashes:
            cell.update(frequency=0, area=None, intensity=None, contrast=None)
        rows = sensitivity(obj, flashes)
        self.assertEqual(len(rows), 165 * 2 * 2 * 3)
        self.assertTrue(all(x["winner"] and x["rank"] == 1 for x in rows))
        for x in summarize(rows):
            self.assertAlmostEqual(x["share"], 1 / 3)
            self.assertEqual((x["ties"], x["wins"], x["flips"]), (165, 0, 0))
            self.assertEqual(x["priority_ranks"], [1, 1, 1, 1])

    def test_angular_resolution_and_replacement(self):
        obj = {"A": [0.25, 0.15, 0.01, 0.2], "B": [0.25, 0.15, 0.01, 0.1]}
        flashes = panel(obj)
        for row in flashes:
            if row["step"] == 1:
                row["frequency"] = 1000
        rows = sensitivity(obj, flashes)
        self.assertEqual(rows, sensitivity(obj, flashes[::-1]))
        for r in rows:
            if r["mode"] == "motion" and r["weights"] == EQUAL:
                self.assertAlmostEqual(r["score"], utility(obj[r["name"]]))
                self.assertEqual(r["winner"], r["name"] == "A")
            if r["mode"] == "flash" and r["threshold"] == 1 and r["weights"] == EQUAL:
                self.assertEqual(r["winner"], r["name"] == "B")
            if r["mode"] == "flash" and r["threshold"] == 2:
                self.assertEqual(r["flash_score"], 0)
                self.assertEqual(r["credit"], 0.5)
        for t, mode in product((1, 2), ("flash", "motion")):
            subset = [
                z for z in summarize(rows) if z["threshold"] == t and z["mode"] == mode
            ]
            self.assertAlmostEqual(fsum(z["share"] for z in subset), 1)
            self.assertEqual(subset[0]["priority_scores"][:3], [0.5, 0.5, 0.5])
            if t == 1 and mode == "flash":
                self.assertEqual(subset[0]["priority_ranks"], [1, 1, 1, 2])

    def test_reversals_vs_equal_weights(self):
        obj = {"A": [0.5, 0.2, 0.1, 0.1], "B": [0.25, 0.1, 0.01, 0.3]}
        rows = sensitivity(obj, panel(obj))
        a = next(x for x in rows if x["priority"] == "motion" and x["name"] == "A")
        self.assertEqual((a["flips"], a["rank_change"], a["rank"]), (1, 1, 2))
        self.assertEqual(a["comparisons"], 1)
        self.assertTrue(all(not r["flips"] for r in rows if r["weights"] == EQUAL))

    def test_pool_before_saturation_and_bad_panels(self):
        obj = {"A": [0.1, 0.1, 0.1, 0.1]}
        cells = panel(obj)
        for row in cells:
            row["frequency"] = 2 * row["repeat"]
        self.assertEqual(activity(cells[0]), 0)
        rows = sensitivity(obj, cells)
        self.assertAlmostEqual(rows[0]["flash_score"], 0.5)
        for invalid in ([], cells[1:], cells + [cells[0]]):
            with self.assertRaises(ValueError):
                sensitivity(obj, invalid)
        with self.assertRaises(ValueError):
            sensitivity({"A": [0, 0, float("nan"), 0]}, cells)
        with self.assertRaises(ValueError):
            summarize(rows[:-1])


if __name__ == "__main__":
    unittest.main()
