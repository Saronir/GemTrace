"""Run from repository root with python3 -m unittest discover -s tests -p test_research.py."""

import itertools
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tools.research import capture
from tools.research.analyze import lower, paired, volume
from tools.research.design import (
    CONTROLS,
    METHODS,
    aggregate,
    dominates,
    manufacture,
    rank,
    scenario,
    search,
    utility,
    violation,
)
from tools.research.engine import digest, trace
from tools.research.report import document
from tools.research.run import LEVELS, LIMITS


class TestResearch(unittest.TestCase):
    def test_collision_and_separation(self):
        bank = [
            scenario(32, s, 0, i)["seed"]
            for s in ("screen", "select", "audit", "confirm")
            for i in range(128)
        ]
        self.assertEqual(len(bank), len(set(bank)))
        self.assertEqual(scenario(3, "audit", 1, 2), scenario(3, "audit", 1, 2))

    def test_culet(self):
        self.assertEqual(manufacture(CONTROLS["round"], {"offsets": [0, 0, 0, -0.004, 0, 0]})[3], 0.0)

    def test_constraint(self):
        z = {
            "wlr": 0.2,
            "spread": 0.1,
            "motion": 0.1,
            "fire": 0.01,
            "score": 0.4,
            "extinction": 0.35,
            "window": 0.02,
        }
        z["return"] = 0.68
        self.assertEqual(violation(z, LIMITS), 0)
        bad = dict(z, window=0.04)
        r = aggregate([z, bad], LIMITS)
        self.assertEqual((r["failures"], r["violation"]), (1, 0.5))
        self.assertTrue(dominates(aggregate([z, z], LIMITS), r))

    def test_hv(self):
        p = [(0.5, 0.6, 0.3, 0.9), (0.3, 0.9, 0.7, 0.4), (0.1, 0.1, 0.1, 0.1), (0.5, 0.6, 0.3, 0.9)]
        oracle = sum(
            (-1) ** (n + 1) * np.prod(np.min(q, axis=0))
            for n in range(1, len(p) + 1)
            for q in itertools.combinations(p, n)
        )
        self.assertAlmostEqual(oracle, volume(p))
        self.assertEqual(volume([]), 0.0)

    def test_front(self):
        rows = [
            {"obj": obj, "failures": 0, "violation": 0}
            for obj in [(1, 2), (2, 1), (1, 1), (1, 1), (0, 1)]
        ]
        self.assertEqual([r["rank"] for r in rank(rows)], [0, 0, 1, 1, 2])

    def test_equal_budget(self):
        def fake(rows):
            return [
                {
                    "obj": r["u"][:4],
                    "score": utility(r["u"][:4]),
                    "n": 1,
                    "failures": 0,
                    "violation": 0.0,
                }
                for r in rows
            ]

        result = {}
        for method in METHODS:
            H, W = search("round", method, 2026, 0, 27, 9, fake)
            self.assertEqual(len({r["geometry"] for r in H}), 243)
            self.assertEqual(W["rank"], 0)
            result[method] = [q["geometry"] for q in H]
        self.assertEqual(result["nsga2"][:27], result["random"][:27])
        self.assertNotEqual(result["nsga2"], result["random"])
        self.assertEqual(
            result["nsga2"], [q["geometry"] for q in search("round", "nsga2", 2026, 0, 27, 9, fake)[0]]
        )

    def test_exact(self):
        self.assertEqual(lower(0, 128), 0.0)
        self.assertAlmostEqual(lower(128, 128, 0.05 / 8), (0.05 / 8) ** (1 / 128))
        self.assertLess(lower(98, 98, 0.05 / 8), 0.95)
        self.assertGreater(lower(99, 99, 0.05 / 8), 0.95)
        with self.assertRaises(ValueError):
            lower(3, 2)

    def test_crn(self):
        x = np.arange(7.0)
        d = paired(x, x + 1.0, np.random.default_rng(400).integers(7, size=(200, 7)))
        self.assertEqual((d["se"], d["low"], d["high"]), (0.0, -1.0, -1.0))
        self.assertGreater(d["independent_se"], 0.0)

    def test_frame_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = capture.fixture(root / "input")
            rows = capture.analyze(cfg, root / "output")
            self.assertEqual(len(rows), 5)
            self.assertLess(max(abs(r["mean_bias"]) for r in rows), 1e-13)
            q = json.loads(cfg.read_text())
            q["band"] = "linear RGB Y"
            for r in q["sequences"]:
                for z in r["frames"]:
                    f = cfg.parent / z["prediction"]
                    image = np.load(f)
                    z["prediction"] = f.stem + ".pfm"
                    (cfg.parent / z["prediction"]).write_bytes(
                        b"PF\n160 160\n-1.0\n"
                        + np.repeat(image[::-1, :, None], 3, axis=2).astype("<f4").tobytes()
                    )
            cfg.write_text(json.dumps(q))
            self.assertLess(
                max(abs(r["mean_bias"]) for r in capture.analyze(cfg, root / "output")), 1e-6
            )
            np.save(cfg.parent / "0_0raw.npy", np.full((160, 160), 4095.0))
            with self.assertRaisesRegex(ValueError, "clipping"):
                capture.analyze(cfg, root / "bad")

    def test_registration(self):
        y, _x = np.mgrid[:64, :64]
        q = capture.align(y.astype(float), np.array([0.5]), np.array([0.0]), [30, 25, 20, 90])
        self.assertAlmostEqual(q[0], 35.0)

    def test_report(self):
        html = document()
        self.assertNotIn("__PAYLOAD__", html)
        self.assertIn("Paired comparison", html)
        self.assertNotIn('src="http', html)

    @unittest.skipUnless(Path("build/gemtrace").exists(), "requires CPU build")
    def test_checked_cache(self):
        binary = Path("build/gemtrace")
        with tempfile.TemporaryDirectory() as tmp:
            args = (
                binary,
                digest(binary.read_bytes()),
                Path(tmp),
                "oec",
                CONTROLS["oec"],
                LEVELS["screen"],
                scenario(9, "audit", 1, 2),
            )
            a = trace(*args)
            self.assertEqual(a, trace(*args))
            path = next(Path(tmp).glob("*/*.json"))
            q = json.loads(path.read_text())
            q["record"]["version"] = "0.0"
            path.write_text(json.dumps(q))
            with self.assertRaisesRegex(ValueError, "Modified"):
                trace(*args)


if __name__ == "__main__":
    unittest.main()
