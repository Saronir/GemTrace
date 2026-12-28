"""Refinement conventions, negative cases, replay and the bounded viewer API."""

import csv
import gzip
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from tools.research.estimators import Arc
from tools.research.refine_analysis import (
    analyze,
    checked_batches,
    conditional,
    group_curves,
    measurements,
    rebin,
    subarc,
    summarize,
)
from tools.research.refinement import (
    MASTER,
    control_jobs,
    jobs,
    protocol,
    record,
    record_path,
    run,
    task,
    validate,
)
from tools.research.refinement_view import live
from tools.research.trajectory import integral, integrate, levels, motion, read_facets


def grid(w, v=3):
    return np.array([(j, p, p % 2) for j in range(v) for p in range(w * w)])


class Angular(unittest.TestCase):
    def test_normalized_quadrature(self):
        self.assertEqual(levels(33), [3, 5, 9, 17, 33])
        for n in levels(33):
            self.assertEqual(integral([7.0] * n), 7.0)
            self.assertAlmostEqual(integral(np.linspace(-8.0, 3.0, n)), -2.5)
        for n in (1, 2, 4, 7, 25):
            with self.assertRaises(ValueError):
                levels(n)
        with self.assertRaises(ValueError):
            integral([1.0])

    def test_motion_lag_and_adjacent(self):
        panes = [{"brightness": i, "fire": i / 4, "extinction": 0} for i in range(33)]
        for n in levels(33):
            q = integrate(panes, lambda a, b: (b - a) / 32, n)
            self.assertEqual(q["brightness"], 16)
            self.assertEqual(q["fire"], 4)
            self.assertEqual(q["motion"], 0.5)
            self.assertEqual(q["adjacent"], 1 / (n - 1))
        with self.assertRaises(ValueError):
            integrate(panes, lambda a, b: 0, 7)

    def test_facets(self):
        a, b = read_facets("pane,facet,Y\n0,3,0\n0,3,2\n0,4,1\n0,5,50\n1,4,1\n1,3,2\n1,4,1\n", 2)
        self.assertEqual(motion(a, b), 0.2)
        self.assertEqual(motion(a, a), 0)
        self.assertEqual(motion({0: (1, 0)}, {0: (1, 0)}), 0)
        with self.assertRaises(ValueError):
            motion({3: (2, 3)}, {4: (2, 3)})

    def test_nested_subarc(self):
        labels = grid(3, 9)
        rng = np.random.default_rng(19)
        field = rng.random((len(labels), 6))
        arc, x = subarc(labels, field, 3, 9)
        self.assertTrue(np.array_equal(arc.labels, grid(3)))
        full = measurements(Arc(labels, 3, 9), field)[0][3]
        short = measurements(arc, x)[0][3]
        self.assertEqual(full, short)


class Spatial(unittest.TestCase):
    def test_child_lookup(self):
        labels = grid(4)
        arc = Arc(labels, 4)
        # Keep only the top-right and bottom-left cells. Fields are in compressed native order.
        coarse = grid(2)
        target = Arc(coarse[np.isin(coarse[:, 1], [1, 2])], 2)
        xyz = np.arange(48)[:, None] + np.arange(6)
        out = rebin(arc, xyz, 4, target, 2)
        expected = np.array([4.5, 10.5, 20.5, 26.5, 36.5, 42.5])[:, None] + np.arange(6)
        np.testing.assert_allclose(out, expected)
        np.testing.assert_array_equal(rebin(target, out, 2, target, 2), out)

    def test_support_and_width(self):
        labels = grid(4)
        arc = Arc(labels[1:], 4)
        with self.assertRaisesRegex(ValueError, "incomplete fine support"):
            rebin(arc, np.ones((47, 6)), 4, Arc(grid(2), 2), 2)
        with self.assertRaisesRegex(ValueError, "Noninteger"):
            rebin(arc, np.ones((47, 6)), 4, Arc(grid(3), 3), 3)
        labels[1, 1] = labels[0, 1]
        with self.assertRaises(ValueError):
            Arc(labels, 4)


class Campaign(unittest.TestCase):
    def setUp(self):
        self.cfg = protocol("study", MASTER, "dummy")

    def test_paths_and_pairing(self):
        main = list(jobs(self.cfg))
        ctrl = list(control_jobs(self.cfg))
        self.assertEqual((len(main), len(ctrl)), (360, 180))
        all_jobs = main + ctrl
        self.assertEqual(
            sum(2 * q["side"] ** 2 * q["spp"] * q["views"] for q, _ in all_jobs), 1530814464
        )
        self.assertEqual(sum(q["views"] for q, _ in all_jobs), 3780)
        self.assertEqual(len({q["seed"] for q, _ in all_jobs}), 36)
        self.assertEqual(len({q["wavelength_seed"] for q, _ in all_jobs}), 72)
        self.assertEqual(len({record_path(Path("."), flags) for _, flags in all_jobs}), 540)
        for q, flags in ctrl:
            _, base = task(self.cfg, q["family"], q["light"], q["rep"], 24, q["spp"], 3)
            self.assertEqual({k for k in base if base[k] != flags[k]}, {"wavelength-seed"})

    def test_numerical_contrasts(self):
        a = np.arange(6, dtype=float)
        draws = np.random.default_rng(52).integers(6, size=(80, 6))
        z = summarize(a + 2, a, draws)
        self.assertEqual((z["delta"], z["rms"], z["se"], z["low"], z["high"]), (2, 2, 0, 2, 2))
        self.assertAlmostEqual(conditional(a - 2, a, draws)["wave_sd"], math.sqrt(2))
        self.assertEqual(conditional(a, a, draws)["wave_high"], 0)

    def test_comparators(self):
        rows = []
        for side, n, _ in self.cfg["plan"]:
            for i in [*range(6), "pool"]:
                for det in ["native", "common"]:
                    rows.append(
                        {
                            "family": "oec",
                            "light": "studio",
                            "side": side,
                            "spp": n,
                            "views": 3,
                            "detector": det,
                            "rep": i,
                            "fire": 0.01,
                            "brightness": 0.75,
                            "extinction": 0.05,
                            "motion": 0.22,
                        }
                    )
        out = group_curves(self.cfg, rows)
        equal = [q for q in out if q["axis"] == "equal" and q["fixed"] == 2048 and q["metric"] == "fire"]
        self.assertEqual([q["x"] for q in equal], [24, 96, 192])
        self.assertEqual({q["paths"] for q in equal}, {7077888})
        self.assertTrue(all(q["reference"] == 24 and q["inside"] is None for q in equal))
        for q in out:
            if q["axis"] != "equal":
                self.assertEqual(q["inside"], None if q["reference"] == q["x"] else True)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            group_curves(self.cfg, rows + rows[:1])

    def test_live_validation(self):
        args = {
            "family": "round",
            "light": "studio",
            "axis": "spectral",
            "fixed": 24,
            "start": 8,
            "end": 32,
            "seed": 4,
        }
        for change in [
            {"bogus": True},
            {"light": "laser"},
            {"family": "emerald"},
            {"start": -4},
            {"end": 8192},
            {"seed": True},
            {"seed": 2**31},
            {"axis": "equal"},
            {"axis": "wavelength"},
            {"axis": "angular", "fixed": 128, "start": 3, "end": 7},
        ]:
            with self.assertRaises(ValueError):
                live("/invalid", args | change)
        with patch("tools.research.refinement_view._lock") as lock:
            lock.acquire.return_value = False
            with self.assertRaisesRegex(ValueError, "running"):
                live("/invalid", args)


@unittest.skipUnless(Path("build/gemtrace").exists(), "Requires default CPU build")
class Replay(unittest.TestCase):
    def test_smoke_replay_resume_and_tampering(self):
        binary = Path("build/gemtrace").resolve()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run(root, "smoke", MASTER, binary, 3)
            result = analyze(root)
            self.assertEqual(result["counts"]["paths"], 1327104)
            self.assertEqual(result["counts"]["poses"], 156)
            self.assertLess(result["counts"]["worst"], 1e-12)
            self.assertEqual(len(result["panes"]), 36)
            self.assertIn("wave_sd", next(q for q in result["curves"] if q["axis"] == "spectral"))
            with patch("subprocess.run", side_effect=AssertionError("Unneeded render")):
                run(root, "smoke", MASTER, binary, 2)
            self.assertEqual(result, analyze(root))
            with self.assertRaisesRegex(ValueError, "changed"):
                run(root, "smoke", MASTER + 1, binary, 2)
            cfg = result["protocol"]
            _, flags = next(jobs(cfg))
            _, d, _ = record(root, cfg, flags)
            d["performance"]["rocking"]["panes"][0]["tilt"] = 3.0
            with self.assertRaisesRegex(ValueError, "angle"):
                validate(d, flags)
            file = record_path(root, flags)
            obj = json.loads(gzip.decompress(file.read_bytes()))
            obj["linear"] += "1"
            file.write_bytes(gzip.compress(json.dumps(obj).encode()))
            with self.assertRaisesRegex(ValueError, "Corrupt"):
                record(root, cfg, flags)
            with (root / "controls.csv").open() as stream:
                lines = list(csv.reader(stream))
            with (root / "controls.csv").open("w") as stream:
                csv.writer(stream).writerows(lines[:-1])
            with self.assertRaisesRegex(ValueError, "incomplete"):
                checked_batches(root, cfg, "controls", control_jobs)

    def test_live_and_nested(self):
        binary = Path("build/gemtrace").resolve()
        args = {
            "family": "oec",
            "light": "studio",
            "seed": 76,
            "axis": "angular",
            "start": 3,
            "end": 5,
            "fixed": 32,
        }
        a, b = live(binary, args)["pair"]
        self.assertEqual(a["seed"], b["seed"])
        self.assertEqual(a["wavelength_seed"], b["wavelength_seed"])
        self.assertAlmostEqual(a["motion"], a["adjacent"])
        a, b = live(binary, args | {"axis": "wavelength", "fixed": 24, "start": 8, "end": 8})["pair"]
        self.assertEqual(a["seed"], b["seed"])
        self.assertNotEqual(a["wavelength_seed"], b["wavelength_seed"])
        self.assertNotEqual(a["fire"], b["fire"])


if __name__ == "__main__":
    unittest.main()
