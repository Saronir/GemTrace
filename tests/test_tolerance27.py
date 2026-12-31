"""Invariants of the paired OEC tolerance experiment."""

import copy
import json
import unittest

from tools.research.design import NAMES, OBJECTIVES, utility
from tools.research.engine import digest
from tools.research.firelab.protocol import encode
from tools.research.validation import tolerance as tol
from tools.research.validation.protocol import ANCHORS


def manifest(profile="smoke"):
    return dict(
        profile=profile,
        master=2701,
        field=30.0,
        blur=60.0,
        binary="test",
        anchors=ANCHORS,
        tolerance=tol.settings(profile),
    )


class Fixture:
    """High scoring P008 fails one training draw. The audit favours P008."""

    def __init__(self, m):
        self.manifest = m
        self.by_geometry = {}
        self.seen = []
        for name, _, center in tol.candidates(m):
            for stage, count in m["tolerance"]["draws"].items():
                for draw in range(count + 1):
                    _, g = tol.perturb(m, stage, draw, center)
                    self.by_geometry[tuple(g)] = (name, draw)

    def key(self, job):
        return digest(encode([self.manifest["binary"], job]).encode())

    def batch(self, jobs):
        for job in jobs:
            name, draw = self.by_geometry[tuple(job[k] for k in NAMES)]
            stage = self.phase.split(" · ")[1]
            self.seen.append(stage)
            raw = {"oec-p008": 0.7, "oec-5375": 0.5}.get(name, 0.3)
            fail = (
                name == "oec-p008"
                and draw == 1
                and stage == "train"
                and job["tilt"] == 2
            )
            pane = {
                "yaw": job["yaw"],
                "elevation": 90 - job["tilt"],
                "return": 0.67999 if fail else 0.68,
                "window": 0.02,
                "extinction": 0.35,
            }
            score = utility([raw] * len(OBJECTIVES))
            yield dict(
                metrics=dict(score=score, **dict.fromkeys(OBJECTIVES, raw)),
                panes=[pane] * 3,
            )


class ToleranceTests(unittest.TestCase):
    def test_cost_and_paired_streams(self):
        for profile, designs, arcs, paths in (
            ("smoke", 9, 189, 1306368),
            ("pilot", 15, 1680, 51609600),
            ("work", 21, 11592, 3845947392),
        ):
            m = manifest(profile)
            self.assertEqual(sum(v["arcs"] for v in tol.plan(m)), arcs)
            self.assertEqual(sum(v["paths"] for v in tol.plan(m)), paths)
            pool = list(tol.candidates(m))
            self.assertEqual(len({tuple(x[2]) for x in pool}), designs)
            paths_seen, waves_seen = set(), set()
            for stage in tol.STAGES:
                for i in range(m["tolerance"]["draws"][stage] + 1):
                    delta, g = tol.perturb(m, stage, i, pool[0][2])
                    alt, h = tol.perturb(m, stage, i, pool[-1][2])
                    self.assertEqual(delta, alt)
                    self.assertEqual(any(delta), i > 0)
                    for j, half in enumerate(m["tolerance"]["half_widths"]):
                        self.assertLessEqual(abs(delta[j]), half)
                        self.assertAlmostEqual(g[j] - pool[0][2][j], delta[j])
                    one, two = (tol.requests(m, stage, i, p) for p in (g, h))
                    for x, y in zip(one, two, strict=True):
                        self.assertEqual(x["seed"], y["seed"])
                        self.assertEqual(x["wavelength-seed"], y["wavelength-seed"])
                        self.assertNotIn(x["seed"], paths_seen)
                        self.assertNotIn(x["wavelength-seed"], waves_seen)
                        paths_seen.add(x["seed"])
                        waves_seen.add(x["wavelength-seed"])

    def test_lock_before_audit_and_rebuild(self):
        m = manifest()
        db = Fixture(m)
        t = {k: [] for k in tol.TABLES}
        tol.run(db, t, lambda: None)
        self.assertEqual(db.seen, ["train"] * 81 + ["audit"] * 108)
        tol.validate(m, t)
        self.assertEqual(len(t["tolerance_draws"]), 63)
        self.assertEqual(len(t["tolerance_records"]), 189)
        for stage in tol.STAGES:
            rows = [x for x in t["tolerance"] if x["stage"] == stage]
            (nominal,) = [x for x in rows if x["nominal_pick"]]
            (robust,) = [x for x in rows if x["robust_pick"]]
            self.assertEqual(nominal["name"], "oec-p008")
            self.assertEqual(robust["name"], "oec-5375")
            self.assertTrue(nominal["nominal_pass"])
            self.assertEqual(nominal["passed"], 1 if stage == "train" else 3)
            self.assertEqual(nominal["return_fail"], 1 if stage == "train" else 0)
            self.assertEqual(nominal["window_fail"] + nominal["extinction_fail"], 0)
            self.assertEqual(robust["yield_delta"], 0.5 if stage == "train" else 0)
            self.assertAlmostEqual(robust["yield_delta_se"], robust["yield_delta"])
            self.assertLess(robust["score_delta"], 0.0)
            self.assertAlmostEqual(robust["score_delta_se"], 0.0)
        with self.assertRaises(ValueError):
            tol.lock(rows)  # even the fully passing audit cannot reselect
        # Verification must survive JSON round-trips but reject tampering.
        tol.validate(json.loads(encode(m)), json.loads(encode(t)))
        for table, key in (
            ("tolerance_records", "seed"),
            ("tolerance_draws", "offsets"),
            ("tolerance", "nominal_pick"),
        ):
            bad = copy.deepcopy(t)
            bad[table][0][key] = None
            with self.assertRaises(ValueError):
                tol.validate(m, bad)

    def test_nominal_exclusion_tail_and_rejection(self):
        s = tol.settings("work")
        draws = [
            dict(
                stage="train",
                name="cut",
                geometry=[0] * 6,
                score=x,
                passed=True,
                min_return=0.7,
                window=0.01,
                max_extinction=0.2,
                return_fail=False,
                window_fail=False,
                extinction_fail=False,
            )
            for x in (0.99, 0.1, 0.3, 0.6, 0.6, 0.6, 0.8)
        ]
        row = tol.summarize(s, "parent", draws)
        self.assertAlmostEqual(row["score"], 0.5)
        self.assertAlmostEqual(row["tail"], 0.2)
        self.assertEqual(row["passed"], 6)
        self.assertAlmostEqual(row["yield_low"], 0.6096657, places=6)
        self.assertEqual(row["yield_high"], 1.0)
        row["nominal_pass"] = False
        self.assertEqual(tol.lock([row]), (None, None))
        tol._finish([row], {"cut": draws}, (None, None))
        self.assertIsNone(row["yield_delta"])
        self.assertFalse(row["robust_pick"] or row["nominal_pick"])


if __name__ == "__main__":
    unittest.main()
