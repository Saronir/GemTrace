"""Acquisition and replay invariants for the optional scintillation sweep."""

import json
import unittest

from tools.research.firelab.protocol import ROOT
from tools.research.scintillation import protocol as p


class Sampling(unittest.TestCase):
    def setUp(self):
        self.work = p.manifest("work", 2602, "test")

    def test_nested_timelines(self):
        m = self.work
        self.assertEqual(p.plan(m)["arcs"], 2412)
        self.assertEqual(p.plan(m)["paths"], 3_328_376_832)
        self.assertEqual(m["steps"], [0.125, 0.25, 0.5, 1, 2, 4, 8])
        for i, step in enumerate(m["steps"]):
            subset = m["angles"][:: 2**i]
            self.assertEqual((subset[0], subset[-1]), (0.125, 16.125))
            self.assertEqual(len(subset), 1 + 128 // 2**i)
            self.assertTrue(all(b - a == step for a, b in zip(subset, subset[1:])))

    def test_sampling_budget_and_streams(self):
        m = self.work
        self.assertEqual(m["widths"], [24, 48, 96, 192, 384])
        self.assertEqual(len(list(p.cells(m))), 9)
        for name, light in p.cells(m):
            captures = [p.spatial(m, name, light, 0, w) for w in m["widths"]]
            self.assertEqual([x["spp"] for x in captures], [4096, 1024, 256, 64, 16])
            self.assertEqual({x["spp"] * x["width"]**2 for x in captures}, {2359296})
            for key in ("seed", "wavelength-seed"):
                streams = []
                for i in (0, 1):
                    seeds = {p.temporal(m, name, light, i, a)[key] for a in m["angles"]}
                    self.assertEqual(len(seeds), 1)
                    streams.append(seeds.pop())
                self.assertNotEqual(*streams)

    def test_known_pulses_on_work_timeline(self):
        import numpy as np
        from tools.research.scintillation.flashes import analyze

        # A bright pulse falls between all one-degree samples. A weaker pulse
        # coincides with the midpoint on even the coarsest grid.
        m = self.work
        a = np.array(m["angles"])
        y = np.ones((len(a), m["temporal_side"], m["temporal_side"]))
        y[28:32, 12:14, 12:14] = 5
        y[62:66, 24:26, 24:26] = 2.5
        for threshold in m["thresholds"]:
            rows = []
            for step in m["steps"]:
                stride = round(step / m["steps"][0])
                stats, _ = analyze(y[::stride], a[::stride], threshold, m["speed"])
                rows.append(stats)
            weak = int(threshold < 2.5)
            expected = [weak + 1] * 3 + [weak] * 4
            self.assertEqual([x["onsets"] for x in rows], expected)
            self.assertEqual(rows[0]["duration_s"], 0.0625)
            self.assertEqual(rows[-1]["duration_s"], 1.0 if weak else None)

    def test_saved_example(self):
        s = json.loads((ROOT / "tools/reference/scintillation.json").read_bytes())
        m = s["protocol"]
        self.assertEqual(m["profile"], "smoke")
        self.assertEqual(s["status"], "complete")
        self.assertEqual(s["counts"]["paths"], p.plan(m)["paths"])
        self.assertEqual(s["counts"]["arcs"], 44)
        n = len(list(p.cells(m))) * m["repeats"]
        self.assertEqual(len(s["spatial"]), n * len(m["widths"]) * 2)
        self.assertEqual(len(s["temporal"]), n * len(m["steps"]))
        self.assertEqual(len(s["flashes"]), len(s["temporal"]) * len(m["thresholds"]))
        self.assertTrue(all(x["comparisons"] == 165 for x in s["utility"]))
