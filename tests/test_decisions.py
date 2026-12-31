"""Sampling inference, decision invariants and the shipped numerical evidence."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tools.research.decision_core import (
    Session,
    encode,
    interval,
    stream,
    write_checked,
)
from tools.research.decision_view import STAGES, document, read
from tools.research.estimator_trial import estimators, threshold_band
from tools.research.estimators import METRICS
from tools.research.run import LIMITS

DATA = json.loads((Path(__file__).resolve().parents[1] / "tools/reference/decisions.json").read_text())


class V17(unittest.TestCase):
    def test_saved_protocol_and_export(self):
        self.assertEqual(set(STAGES), set(DATA))
        page = document()
        for key, data in DATA.items():
            self.assertEqual(data["protocol"]["stage"], key)
            self.assertIn("sections." + key, page)
            self.assertLess(data["counts"]["closure"], 1e-9)
            self.assertLessEqual(data["counts"]["paths"], data["counts"]["logical_paths"])
        self.assertNotIn("__SECTIONS__", page)
        self.assertNotIn("__DATA__", page)

    def test_interval(self):
        self.assertEqual(interval([3, 3, 3])["low"], 3)
        self.assertEqual(interval([1, 2, 4]), interval([1, 2, 4]))
        self.assertIsNone(interval([0])["high"])
        for x in ([], [np.inf], [np.nan], [[2]]):
            with self.assertRaises(ValueError):
                interval(x)

    def test_role_separation(self):
        self.assertEqual(
            len({stream(43, k, i) for k in ["pilot", "audit", "fit"] for i in range(60)}), 180
        )

    def test_sealed_records(self):
        cfg = DATA["estimators"]["protocol"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "estimators"
            p = root / "protocol.json"
            with self.assertRaises(ValueError):
                write_checked(p, encode(cfg), True)
            self.assertFalse(root.exists())
            write_checked(p, encode(cfg), False)
            args = [tmp, "estimators", cfg["profile"], cfg["seed"], None, 1, cfg["settings"]]
            with Session(*args, replay=True) as s:
                s.add("x", 64, 0, 0, 1)
                s.add("x", 64, 0, 0, 1)
                self.assertEqual((len(s.stats), s.logical_paths), (1, 128))
                with self.assertRaises(ValueError):
                    s.add("x", 32, 0, 0, 1)
                with self.assertRaises(ValueError):
                    s.seal("missing", {})
            args[3] += 1
            with self.assertRaises(ValueError):
                Session(*args, replay=True)
            self.assertEqual(p.read_text(), encode(cfg))
            self.assertFalse((root / "locks").exists())

    def test_reject_mixed_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            for i, stage in enumerate(["a", "b"]):
                manifest = {"stage": stage, "profile": "smoke", "seed": i}
                write_checked(Path(tmp) / stage / "summary.json", encode({"protocol": manifest}), False)
            with self.assertRaises(ValueError):
                read(Path(tmp), ["a", "b"])

    def test_split_pool_nonlinearity(self):
        class Quadratic:
            def evaluate(self, x):
                return {k: float(x) ** 2 for k in METRICS}, None

        out = estimators(Quadratic(), np.array([0.0, 0.0, 2.0, 2.0]))
        self.assertEqual([out[k]["fire"] for k in ("average", "pool", "corrected")], [2, 1, 0])

    def test_threshold_pixel_mask(self):
        class Mask:
            panes = (([0, 1], None, None),)

        self.assertEqual(threshold_band(Mask(), np.array([[0, 0.1], [0, 1.9], [0, 100]])), 0.5)

    def test_brightness_is_linear(self):
        rows = DATA["estimators"]["rows"]
        self.assertLess(DATA["estimators"]["worst"], 3e-11)
        for q in rows:
            if q["metric"] == "brightness" and q["method"] == "pool":
                for r in rows:
                    if r["method"] != "long" and all(
                        q[i] == r[i] for i in ("family", "light", "metric", "spp")
                    ):
                        self.assertAlmostEqual(q["value"], r["value"], places=12)


class V18(unittest.TestCase):
    def test_joint_limit(self):
        from tools.research.threshold_trial import contrast

        x = {"return": LIMITS[0], "extinction": LIMITS[1], "window": LIMITS[2]}
        y = dict(x, extinction=LIMITS[1] + 1e-6)
        self.assertEqual(contrast(x, y, LIMITS)["loss"], 1)
        self.assertEqual(contrast(y, x, LIMITS)["gain"], 1)
        d = contrast(y, dict(x, window=0.5), LIMITS)
        self.assertEqual((d["flip"], d["crosses_extinction"]), (0, 1))

    def test_panels(self):
        from tools.research.optical_runs import panel

        self.assertEqual(len({q["light"] for q in panel(3, "pilot", 1, 6)}), 3)
        with self.assertRaises(ValueError):
            panel(3, "pilot", 1, 4)

    def test_block_means(self):
        from tools.research.threshold_trial import contrast, summarize

        base = {"return": 0.8, "extinction": 0.2, "window": 0.01}
        rows = [
            dict(
                family="oec",
                block=b,
                light="studio",
                sample="random",
                pair="x",
                limits="primary",
                **contrast(base, dict(base, extinction=e), LIMITS),
            )
            for b, e in [(0, 0.6), (1, 0.2), (1, 0.2)]
        ]
        for q in summarize(rows):
            self.assertEqual((q["flip"], q["blocks"], q["pairs"]), (0.5, 2, 3))


class V19(unittest.TestCase):
    def test_set_conventions(self):
        from tools.research.design import SCALES
        from tools.research.search_trial import hypervolume, jaccard

        self.assertIsNone(jaccard([], []))
        self.assertEqual(jaccard([1, 1, 3], [1, 2]), 1 / 3)
        self.assertEqual(hypervolume([]), 0)
        self.assertAlmostEqual(hypervolume([{"obj": SCALES}]), 1 / 16)

    def test_avoid_pseudoreplication(self):
        from tools.research.search_trial import summarize

        x = {"family": "oec", "method": "grid", "block": 0, "change": 0}
        with self.assertRaises(ValueError):
            summarize([x, x], ["change"])

    def test_matched_budget(self):
        from tools.research.search_trial import SETTINGS

        self.assertGreaterEqual(SETTINGS["smoke"]["width"], 12)
        d = DATA["search"]
        p = d["protocol"]["settings"]
        self.assertEqual(
            d["counts"]["logical"],
            2 * 3 * 2 * p["blocks"] * p["generations"] * p["population"] * p["train"],
        )
        for r in d["rows"]:
            if r["method"] != "nsga2":
                self.assertEqual(r["design_overlap"], 1)


class V20(unittest.TestCase):
    def test_independence(self):
        from tools.research.front_audit import independent

        for batches in [([{"seed": 1}, {"seed": 1}],), ([{"seed": 1}], [{"seed": 1}])]:
            with self.assertRaises(ValueError):
                independent(*batches)

    def test_signed_contrast_and_empty_front(self):
        from tools.research.front_audit import audit_scores

        points = [
            {"id": i, "score": s, "obj": (s,) * 4, "failures": 0, "violation": 0, "n": 3}
            for i, s in enumerate([0.4, 0.6])
        ]
        results, front = audit_scores(
            points, {"x": {"best": 1, "front": []}, "y": {"best": 0, "front": [0, 1]}}, 0
        )
        self.assertEqual(front, {1})
        self.assertAlmostEqual(results["x"]["gap"], -0.2)
        self.assertEqual(results["x"]["hv"], 0)
        self.assertIsNone(results["x"]["retention"])
        self.assertEqual(results["y"]["retention"], 0.5)

    def test_locked_dependency(self):
        from tools.research.engine import digest

        d = DATA["audit"]
        self.assertEqual(d["training_hash"], digest(encode(DATA["search"]).encode()))
        self.assertEqual(
            d["counts"]["unique"], len(d["catalog"]) * 2 * d["protocol"]["settings"]["scenes"]
        )
        for b in d["blocks"]:
            self.assertLessEqual(b["surviving"], b["feasible"])
            self.assertLessEqual(b["feasible"], b["locked"])
            self.assertLessEqual(b["hv"], b["union_hv"] + 1e-12)


class V21(unittest.TestCase):
    def test_priority_and_charge(self):
        from tools.research.allocation_trial import choose

        def pair(s, e):
            return [{"score": s, "scenes": [{"return": 0.8, "window": 0.01, "extinction": e}]}] * 2

        v = [pair(0.1, 0.35), pair(0.2, 0.1), pair(0.5, 0.01), pair(0.3, 0.1)]
        costs, ranks = choose(v, 11, 8)
        self.assertGreater(ranks[0], ranks[1])
        self.assertEqual(costs["adaptive"], [24, 8, 24, 8])
        self.assertEqual({sum(c) for c in costs.values()}, {64})
        for inputs, unit in [(v[:-1], 8), (v, 9)]:
            with self.assertRaises(ValueError):
                choose(inputs, 11, unit)

    def test_path_weighting(self):
        from tools.research.allocation_trial import mix

        class TestArc:
            labels = np.array([1])

            def evaluate(self, a):
                return {"fire": float(a[0]) ** 2, "motion": 0}, None

        def entry(spp, y):
            return {
                "arc": TestArc(),
                "field": np.array([y]),
                "scene": 1,
                "spp": spp,
                "metrics": {"wlr": y, "spread": 0.1, "window": 0, "return": 0.9},
            }

        a, b = entry(8, 0), entry(24, 1)
        self.assertEqual(mix([a, b])["fire"], 0.75**2)
        self.assertEqual(mix([a, b])["wlr"], 0.5)
        with self.assertRaises(ValueError):
            mix([a, dict(b, scene=2)])

    def test_independent_replication(self):
        from tools.research.compare_allocation import combine

        main = DATA["allocation"]
        with self.assertRaises(ValueError):
            combine(DATA, main)
        follow = main["replication"]
        self.assertEqual(combine(DATA, follow), DATA)
        with self.assertRaises(ValueError):
            combine(DATA, dict(follow, protocol=dict(follow["protocol"], profile="smoke")))
        for d in [main, follow]:
            p = d["protocol"]["settings"]
            self.assertGreaterEqual(p["width"], 12)
            for b in d["blocks"]:
                self.assertEqual(
                    b["train_paths"], 6 * p["width"] ** 2 * 4 * p["unit"] * p["count"] * p["train"]
                )
                if not b["changed"]:
                    self.assertEqual((b["delta_score"], b["delta_pass"]), (0, 0))
