"""Unit and reconstruction checks for the locked pair decision experiment."""

import copy
import unittest
from unittest.mock import patch

from tools.research.paired import decision as d, protocol


def manifest(profile="smoke"):
    return protocol.manifest(profile, 2901, "fixture")


class Rig:
    """Scoring the separate films favours N2 while pooling favours Steep."""

    def __init__(self, m):
        self.manifest = m

    def key(self, x):
        return d._key(self.manifest, x)

    def batch(self, jobs):
        for x in jobs:
            steep = x["lower-half"] < 0.55
            tilt, yaw = x["tilt"], x["yaw"]
            panes = [
                dict(
                    light=x["light"],
                    yaw=y,
                    elevation=90 - a,
                    extinction=0.1,
                    window=0.01,
                    **{"return": 0.74}
                )
                for y, a in [(yaw - 180, tilt), (yaw, 0.1), (yaw, tilt)]
            ]
            v = dict(wlr=0.3, spread=0.3, fire=0.01 if steep else 0.02, motion=0.1)
            yield dict(
                mask="m",
                panes=panes,
                xyz=[0.0],
                metrics=v,
                transport={"surface_hits": 10},
                arc=MockArc(steep, panes),
            )

    def probes(self, jobs):
        for x in jobs:
            yield dict(
                dx=0.5,
                dy=0.5,
                density=x["density"],
                hits=100,
                direct=1,
                window=0.01,
                **{"return": 0.74}
            )


class MockArc:
    def __init__(self, steep, panes):
        self.steep = steep
        self.panes = panes

    def evaluate(self, x):
        return dict(fire=0.012 if self.steep else 0.010, motion=0.1), self.panes


class DecisionStudy(unittest.TestCase):
    def test_cohorts_and_budget(self):
        m = manifest("overnight")
        p = d.plan(m)[0]
        self.assertEqual((p["paths"], p["grids"], p["arcs"]), (8663334912, 1152, 23040))
        designs = list(d.perturbations(m))
        self.assertEqual(len(designs), 96)
        self.assertEqual([k["sign"] for k, x in designs[:64]], [0] * 64)
        for (left, a), (right, b) in zip(designs[64::2], designs[65::2]):
            self.assertEqual(left["block"], right["block"])
            self.assertLess(a[2], 0)
            self.assertEqual(a, b[:2] + [-b[2]] + b[3:])
        self.assertNotEqual(designs, list(d.perturbations(dict(m, master=2902))))

    def test_streams(self):
        m = manifest("overnight")

        def streams(tag, name, arm):
            group = dict(light="studio", guard=0, arm=arm)
            return [
                (x["seed"], x["wavelength-seed"])
                for x in d._jobs(m, tag, m["anchors"][name], group)
            ]

        tag = next(d.perturbations(m))[0]
        a, b = d.NAMES
        trial = streams(tag, a, "standard")
        self.assertEqual(trial, streams(tag, b, "keep-tir"))
        ref = streams(tag, a, "reference")
        self.assertEqual(len(set(ref + trial)), 6)
        self.assertTrue(
            set(trial).isdisjoint(streams(dict(tag, cohort="mirror"), a, "standard"))
        )

    def test_choices(self):
        for a, b, gap, winner in [
            ("pass", "pass", 0.001, "tie"),
            ("pass", "pass", -0.002, "n2"),
            ("pass", "pass", 0.002, "steep"),
            ("pass", "fail", -0.002, "steep"),
            ("fail", "pass", 0.002, "n2"),
            ("fail", "fail", 0.002, "neither"),
            ("unresolved", "pass", 0.0, "unresolved"),
        ]:
            self.assertEqual(d.choice(a, b, gap, 0.001), winner)

    def test_reduction_and_replay(self):
        m = manifest()
        db = Rig(m)
        t = {k: [] for k in d.TABLES}
        with patch.object(d.directions, "batches", lambda db, jobs: db.probes(jobs)):
            d.run(db, t, lambda: None)
        d.validate(m, t)
        self.assertEqual([r["reversals"] for r in t["decision"]], [0, 0, 2, 0, 2])
        self.assertEqual(len(t["decision_pairs"]), 6 * 7)
        self.assertEqual([r["n"] for r in t["pavilion"]], [2, 2])
        self.assertTrue(all(r["n"] == 2 for r in t["decision"]))
        for key, field, value in (
            ("probes", "density", 1),
            ("decision_records", "policy", "stale"),
            ("decision", "gap", 1),
            ("decision_draws", "offsets", []),
            ("decision_pairs", "choice", "stale"),
            ("pavilion", "n", 10),
        ):
            broken = copy.deepcopy(t)
            broken[key][0][field] = value
            with self.assertRaises(ValueError):
                d.validate(m, broken)


if __name__ == "__main__":
    unittest.main()
