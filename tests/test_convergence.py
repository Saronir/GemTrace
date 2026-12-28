"""Regression tests for spectral sampling, nonlinear observables and replay safeguards."""

import gzip
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tools.research import convergence as cv
from tools.research import dashboard
from tools.research.engine import digest
from tools.research.estimators import Arc, change, decode, fire, slope, statistics
from tools.research.precision import ci, pool_sensitivity, reference_resamples

BINARY = Path("build/gemtrace")


class TestReduction(unittest.TestCase):
    def setUp(self):
        self.arc = Arc(np.array([(j, i, i) for j in range(3) for i in range(2)]), 2)
        self.x = np.ones((6, 6))
        self.x[::2, :] = 0

    def test_known_changes(self):
        w = np.array([2, 1, 0])
        z = np.array([1, 4, 1])
        self.assertAlmostEqual(
            change((w, np.array([1.0, 2.0, 0.0])), (z, np.array([3.0, 1.0, 1.0]))), 3 / 7
        )
        self.assertEqual(change((w, w * 0), (z, z * 0)), 0.0)
        with self.assertRaises(ValueError):
            change((w, w), (w * 0, w))

    def test_chromaticity(self):
        self.assertEqual(fire(self.x[:, :3], self.x[:, 3:]), 0)
        self.assertEqual(fire(self.x[:, :3], self.x[:, 3:] * 0), 0)
        self.assertAlmostEqual(
            fire(np.array([[1.0, 1.0, 1.0]]), np.array([[0.0, 1.0, 0.0]])),
            np.hypot(4 / 19, 9 / 19 - 9 / 15),
        )

    def test_pool_and_stationary(self):
        z = 1 - self.x
        a = self.arc.evaluate(self.x)[0]
        self.assertEqual(a, {"brightness": 0.5, "fire": 0.0, "motion": 0.0, "extinction": 0.5})
        self.assertEqual(self.arc.null(self.x, z)["stationary"], 1.0)
        self.assertEqual(self.arc.null(self.x, self.x)["stationary"], 0.0)
        rows = list(pool_sensitivity("unit", self.arc, np.stack([self.x, z]), 8))
        self.assertEqual([r["mean"] for r in rows if r["metric"] == "extinction"], [0.5, 0.0])
        self.assertEqual([r["mean"] for r in rows if r["metric"] == "brightness"], [0.5, 0.5])
        boot = reference_resamples(self.arc, np.stack([self.x, z]), np.random.default_rng(5))
        self.assertEqual(set(boot["extinction"]), {0.0, 0.5})
        self.assertEqual(set(boot["brightness"]), {0.5})

    def test_variances_and_rate(self):
        a = np.array([1.0, 3.0, 5.0])
        d = statistics(a, a + 2)
        self.assertEqual(d["sd"], 2)
        self.assertEqual(d["wavelength_fraction"], 0.5)
        self.assertEqual(d["between_variance"], 3.0)
        self.assertIsNone(statistics(a * 0, a)["wavelength_fraction"])
        self.assertGreater(statistics(a, a + 5)["wavelength_fraction"], 1)
        self.assertAlmostEqual(slope([4, 16, 64], [0.5, 0.25, 0.125]), 0.5)
        self.assertIsNone(slope([4, 16, 64], [0.5, 0, 0.125]))
        self.assertEqual(ci([np.nan, 1]), (None, None))

    def test_decode(self):
        h = "pane,pixel,facet,X,Y,Z,X0,Y0,Z0\n"
        for row in ["0.1,1,2,1,1,1,1,1,1", "0,1,2,nan,1,1,1,1,1", "1,1,2"]:
            with self.assertRaises(ValueError):
                decode(h + row)
        with self.assertRaises(ValueError):
            Arc(np.array([(j, 0, 0) for j in range(3) for _ in range(2)]), 2)

    def test_randomization(self):
        p = cv.protocol("study", 52, "abc")
        jobs = list(cv.jobs(p))
        self.assertEqual(len(jobs), 400)
        seeds = {}
        for meta, flags in jobs:
            key = (meta["case"], meta["group"], meta["rep"])
            path, arms = seeds.setdefault(key, (flags["seed"], {}))
            self.assertEqual(path, flags["seed"])
            value = arms.setdefault(meta["arm"], flags["wavelength-seed"])
            self.assertEqual(value, flags["wavelength-seed"])
        all_seeds = [s for path, arms in seeds.values() for s in (path, *arms.values())]
        for meta, flags in cv.jobs(cv.protocol("reference", 52, "abc")):
            all_seeds.extend([flags["seed"], flags["wavelength-seed"]])
        self.assertEqual(len(all_seeds), len(set(all_seeds)))

    def test_invalid_live_parameters(self):
        valid = {"family": "oec", "light": "studio", "spp": 8, "seed": 10}
        for bad in [
            {"seed": True},
            {"spp": 64},
            {"light": "other"},
            {"family": "bad"},
            {"extra": 1},
        ]:
            with self.assertRaises(ValueError):
                dashboard.live(None, {**valid, **bad})


@unittest.skipUnless(BINARY.is_file(), "Build the CPU executable to test the renderer bridge")
class TestNative(unittest.TestCase):
    def test_native_integrity(self):
        p = cv.protocol("smoke", 123, digest(BINARY.read_bytes()))
        with tempfile.TemporaryDirectory() as folder:
            store = Path(folder)
            draws = []
            for meta, flags in list(cv.jobs(p))[0:8:4]:
                metrics, report, text = cv.get_record(store, p, flags, BINARY)
                labels, values = decode(text)
                arc = Arc(labels, p["width"])
                scores, _ = arc.evaluate(values, report["performance"]["rocking"]["panes"])
                for k, v in scores.items():
                    self.assertAlmostEqual(v, metrics[k], places=12)
                draws.append((values, dashboard.frames(text)))
                self.assertEqual(cv.get_record(store, p, flags)[2], text)
            x, z = draws
            expected = arc.null(x[0], z[0])["stationary"]
            actual = np.mean([dashboard.stationary(a, b) for a, b in zip(x[1], z[1], strict=True)])
            self.assertAlmostEqual(actual, expected)
            raw = cv.record_path(store, flags)
            saved = json.loads(gzip.decompress(raw.read_bytes()))
            saved["linear"] += "x"
            raw.write_bytes(gzip.compress(json.dumps(saved).encode()))
            with self.assertRaisesRegex(ValueError, "Corrupt"):
                cv.get_record(store, p, flags)

    def test_unsupported_options(self):
        with tempfile.TemporaryDirectory() as folder:
            for args in [
                "analyze --signals on --frames 1",
                "analyze --signals maybe",
                "analyze --wavelength-seed 1 --spp 9",
                "render --wavelength-seed 1",
            ]:
                r = subprocess.run(
                    [BINARY, *args.split(), "--output", str(Path(folder) / "bad.json")],
                    capture_output=True,
                    check=False,
                    timeout=10,
                )
                self.assertNotEqual(r.returncode, 0)
                self.assertTrue(r.stderr)
