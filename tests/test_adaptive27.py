"""Deterministic controls for paired finalist selection and replay."""

from copy import deepcopy
from math import isclose
from types import SimpleNamespace
import unittest

from tools.research.certification.protocol import ANCHORS, P008
from tools.research.design import utility
from tools.research.engine import digest
from tools.research.firelab.protocol import encode
from tools.research.validation import adaptive as race


def manifest(profile="smoke"):
    return dict(
        binary="fixture",
        master=2701,
        field=30.0,
        blur=60.0,
        profile=profile,
        anchors={**ANCHORS, "oec-p008": P008},
        adaptive=race.settings(profile),
    )


def sample(m, reverse=False):
    """An exact stream fixture. The holdout can prefer the opposite cut."""
    holdout = {
        race.request(m, P008, b, "holdout", i, light)["seed"]
        for b in range(m["adaptive"]["blocks"])
        for i in range(m["adaptive"]["held"])
        for light in m["adaptive"]["lights"]
    }

    def batch(jobs):
        for x in jobs:
            value = x["lower-half"]
            if reverse and x["seed"] in holdout:
                value = 1 - value
            v = {k: value for k in race.OBJECTIVES}
            v.update(score=utility(v.values()), extinction=0.1, window=0.01)
            v["return"] = 0.65 if x["lower-half"] > 0.56 else 0.70
            yield {"metrics": v}

    db = SimpleNamespace(
        manifest=m, batch=batch, key=lambda x: digest(encode([m["binary"], x]).encode())
    )
    tables = {k: [] for k in race.TABLES}
    race.run(db, tables, lambda: None)
    race.validate(m, tables)
    return tables


class FinalistTests(unittest.TestCase):
    def test_streams_and_camera_plan(self):
        for profile, count, paths in (
            ("smoke", 80, 552960),
            ("pilot", 768, 75497472),
            ("work", 5376, 4756340736),
        ):
            m = manifest(profile)
            self.assertEqual(sum(x["arcs"] for x in race.plan(m)), count)
            self.assertEqual(sum(x["paths"] for x in race.plan(m)), paths)
            pool = race.pool(m)
            self.assertEqual(len(pool), 8)
            self.assertEqual(pool["oec-p008"][4], 0.5065280776)
            for key in ("seed", "wavelength-seed"):
                streams = set()
                for role in ("select", "holdout"):
                    for i in range(2):
                        values = {
                            race.request(m, g, 0, role, i, "studio")[key]
                            for g in pool.values()
                        }
                        self.assertEqual(len(values), 1)
                        streams.update(values)
                self.assertEqual(len(streams), 4)

    def test_noise_protects_challenger_and_pairing_cancels_common_noise(self):
        scores = {
            "leader": [0.8, 0.8],
            "stable": [0.79, 0.79],
            "variable": [0.55, 0.99],
            "out": [0.5, 0.5],
        }
        self.assertEqual(race.halve(scores, 0)[1], ["leader", "stable"])
        leader, keep, trace = race.halve(scores, 1.5)
        self.assertEqual((leader, keep), ("leader", ["leader", "variable"]))
        self.assertGreater(trace[1]["upper_gap"], 0)
        d, se = race.paired([0.875, 0.5, 0.75], [0.75, 0.375, 0.625])
        self.assertEqual(d, 0.125)
        self.assertEqual(se, 0)
        with self.assertRaises(ValueError):
            race.paired([1, 2], [1])

    def test_holdout_cannot_choose_policy_or_cut(self):
        m = manifest()
        a, b = sample(m), sample(m, reverse=True)
        self.assertEqual(a["adaptive_trace"], b["adaptive_trace"])
        self.assertEqual(len(a["adaptive_records"]), 80)
        self.assertEqual(len(a["adaptive_trace"]), 14)
        self.assertEqual(len(a["finalists"]), 8)
        for x, y in zip(a["adaptive"], b["adaptive"], strict=True):
            for key in ("name", "method", "repeats", "budget", "selected_score"):
                self.assertEqual(x[key], y[key])
            self.assertEqual(x["name"], "oec-n2")
            self.assertEqual(x["audit_rank"], 1)
            self.assertEqual(y["audit_rank"], 8)
            self.assertFalse(x["audit_pass"])
            self.assertTrue(y["regret"] > x["regret"])
        self.assertEqual([r["repeats"] for r in a["adaptive"]], [2, 2, 4, 6, 6, 14])
        self.assertEqual([r["budget"] for r in a["adaptive_summary"]], [16, 32, 48])
        self.assertTrue(all(r["gain_se"] is None for r in a["adaptive_summary"]))

    def test_paired_across_blocks(self):
        m = manifest("pilot")
        rows = sample(m)["adaptive_summary"]
        for row in rows:
            self.assertEqual(row["blocks"], 3)
            self.assertEqual(row["ties"], 3)
            self.assertEqual(row["gain_se"], 0)
            self.assertTrue(
                isclose(row["gain"], row["equal_regret"] - row["adaptive_regret"])
            )

    def test_extra_adaptive_samples_do_not_leak_to_equal_policy(self):
        m = manifest()
        tables = {k: [] for k in race.TABLES}

        def fetch(role, coords, jobs):
            for name, repeat, _ in coords:
                if name == "oec-p008":
                    value = 0.60 if role == "holdout" else 0.70
                elif name == race.REFERENCE:
                    # Only the adaptive policy is allowed to see samples 7–14.
                    value = (
                        0.80 if role == "holdout" else (0.65 if repeat < 6 else 0.95)
                    )
                else:
                    value = 0.45
                yield {
                    "score": value,
                    "return": 0.72,
                    "window": 0.01,
                    "extinction": 0.05,
                }

        race._block(m, 0, fetch, tables)
        choices = tables["adaptive"]
        self.assertEqual(
            [r["name"] for r in choices], ["oec-p008"] * 5 + [race.REFERENCE]
        )
        self.assertAlmostEqual(choices[-1]["gain"], 0.2)
        self.assertEqual(choices[-1]["gain_se"], 0)
        self.assertEqual(choices[-1]["regret"], 0)
        self.assertAlmostEqual(choices[-2]["regret"], 0.2)

    def test_damage_detected(self):
        m = manifest()
        t = sample(m)
        for table, key, change in (
            ("adaptive_records", "key", "invalid"),
            ("adaptive_records", "wave_seed", 0),
            ("adaptive_records", "score", float("nan")),
            ("adaptive_trace", "gap", 12.0),
            ("adaptive", "name", "tampered"),
            ("adaptive_summary", "ties", 7),
            ("finalists", "delta", 5.1),
        ):
            with self.subTest(table=table, key=key):
                bad = deepcopy(t)
                bad[table][0][key] = change
                with self.assertRaises(ValueError):
                    race.validate(m, bad)
        t["adaptive_records"].pop()
        with self.assertRaises(ValueError):
            race.validate(m, t)


if __name__ == "__main__":
    unittest.main()
