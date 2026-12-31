"""Nested OEC search and held-out evaluation contracts."""

import copy
import unittest
from collections import defaultdict

from tools.research.certification import search
from tools.research.design import NAMES
from tools.research.firelab.protocol import encode
from tools.research.engine import digest


def manifest(profile="smoke"):
    return dict(
        field=30, blur=60, master=2601, profile=profile, search=search.settings(profile)
    )


class FakeStore:
    """Cheap exact records. Simulate a near-normal return failure on one control."""

    def __init__(self, m):
        self.manifest = m
        self.jobs = []

    def key(self, job):
        return digest(encode(job).encode())

    def batch(self, jobs):
        self.jobs.extend(jobs)
        results = []
        for job in jobs:
            geometry = [job[k] for k in NAMES]
            score = 0.6 if geometry == self.manifest["search"]["controls"][0] else 0.5
            gate = 0.67 if score > 0.5 and job["tilt"] == 0.1 else 0.69
            pane = {
                "light": job["light"],
                "yaw": job["yaw"],
                "elevation": 90 - job["tilt"],
                "return": gate,
                "extinction": 0.20,
                "window": 0.01,
            }
            values = dict.fromkeys(search.OBJECTIVES, score)
            results.append(
                dict(
                    metrics=dict(pane, score=score, **values), panes=[None, None, pane]
                )
            )
        return results


class SearchTests(unittest.TestCase):
    def test_frozen_budgets_and_independent_banks(self):
        for profile in ("smoke", "pilot", "work"):
            m = manifest(profile)
            s = m["search"]
            self.assertEqual(s["controls"][0][4], 0.5375)
            self.assertEqual(s["controls"][1][4], 0.5694522299)
            self.assertFalse(
                set(map(tuple, s["guard"])) & set(map(tuple, s["audit_view"]))
            )
            streams = defaultdict(set)
            for block in (0, 1):
                for role in search.ROLES:
                    a, b = [search.requests(m, block, g, role) for g in s["controls"]]
                    for x, y in zip(a, b, strict=True):
                        self.assertEqual(x["seed"], y["seed"])
                        self.assertEqual(x["wavelength-seed"], y["wavelength-seed"])
                        for key in ("seed", "wavelength-seed"):
                            self.assertNotIn(x[key], streams[key])
                            streams[key].add(x[key])
            self.assertEqual(s["bounds"][-1], [0.5, 0.575])
        p = search.plan(manifest("work"))
        self.assertEqual(sum(r["paths"] for r in p), 5573836800)
        self.assertEqual(sum(r["arcs"] for r in p), 17280)

    def test_prefix_regret_and_paused_inventory(self):
        m = manifest("pilot")
        db = FakeStore(m)
        t = {k: [] for k in search.TABLES}
        search.run(db, t, lambda: None)
        search.validate(m, t)
        s = m["search"]
        self.assertLessEqual(len(db.jobs), sum(x["arcs"] for x in search.plan(m)))
        self.assertEqual(len(t["search"]), len(s["budgets"]) * s["starts"] * 4)
        for r in t["search"]:
            if r["policy"] == "ordinary":
                self.assertEqual(r["false_accepts"], 1)
                self.assertEqual(r["lower"], 0.5375)
                self.assertTrue(r["selected_pass"])
                self.assertFalse(r["audit_pass"])
                self.assertIsNone(r["regret"])
                self.assertIsNone(r["global_regret"])
            else:
                self.assertEqual(r["false_accepts"], 0)
                self.assertTrue(r["eligible"])
                self.assertEqual(r["audit_rank"], 1)
                self.assertEqual(r["regret"], 0)
                self.assertEqual(r["global_regret"], 0)
        self.assertNotEqual(
            *(
                [
                    x["geometry"]
                    for x in t["search_pool"]
                    if x["block"] == b and x["method"] == "random" and x["id"] >= 2
                ]
                for b in (0, 1)
            )
        )
        # A corrupted summary must fail before marking a run complete.
        bad = copy.deepcopy(t)
        bad["search"][0]["regret"] = 0
        with self.assertRaises(ValueError):
            search.validate(m, bad)
        t["search_records"].pop()
        with self.assertRaises(ValueError):
            search.validate(m, t)

    def test_local_vs_full_pool_and_no_feasible_design(self):
        def grade(score, fail=False):
            return dict(
                score=score,
                failures=int(fail),
                violation=float(fail),
                min_return=0.67 if fail else 0.69,
                max_extinction=0.10,
                window=0.01,
            )

        pool = [
            dict(
                block=0,
                method="random",
                id=i,
                name=str(i),
                geometry=[0.5] * 6,
                ordinary=grade(1 - i / 10),
                audit=grade(0.5 + i / 10),
            )
            for i in range(3)
        ]
        lock = {("random", 2, "ordinary"): "0"}
        pick = next(search.decisions(pool, lock))
        self.assertEqual(pick["audit_rank"], 2)
        self.assertAlmostEqual(pick["regret"], 0.1)
        self.assertAlmostEqual(pick["global_regret"], 0.2)
        for x in pool:
            x["audit"] = grade(0.5, True)
        pick = next(search.decisions(pool, lock))
        self.assertIsNone(pick["regret"])
        self.assertIsNone(pick["global_regret"])
        self.assertIsNone(pick["audit_best"])
        self.assertEqual(pick["feasible"], 0)


if __name__ == "__main__":
    unittest.main()
