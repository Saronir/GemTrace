"""Paired N2 optimization, conditional quadrature and locked decisions."""

import copy
import json
import unittest
from unittest.mock import patch

from tools.research.certification import protocol
from tools.research.design import NAMES, OBJECTIVES, utility
from tools.research.firelab.protocol import encode
from tools.research.focus import cuts


def manifest(profile="smoke"):
    return dict(
        profile=profile,
        field=30.0,
        blur=60.0,
        binary="fixture",
        master=2801,
        anchors={**protocol.ANCHORS, "oec-steep": protocol.STEEP},
        cuts=cuts.settings(profile),
    )


class Rig:
    """Training favours short N2 on score, steep N2 on yield. Reverse this at audit."""

    def __init__(self, m):
        self.manifest = m
        self.by_geometry = {}
        self.streams = set()
        for name, g in cuts.candidates(m):
            for stage, n in m["cuts"]["draws"].items():
                for draw in range(n + 1):
                    _, shape = cuts.perturb(m, stage, draw, g)
                    self.by_geometry[tuple(shape)] = name, draw

    def batch(self, jobs):
        for job in jobs:
            name, draw = self.by_geometry[tuple(job[k] for k in NAMES)]
            self.streams.add((job["seed"], job["wavelength-seed"]))
            stage = self.phase.split(" · ")[1]
            strength = {"oec-5375": 0.9, "oec-steep": 0.6}.get(name, 0.3)
            fail = draw and name == ("oec-5375" if stage == "train" else "oec-steep")
            # Force both stages to query the same nominal control refinement.
            ret = 0.679 if not draw else (0.65 if fail else 0.73)
            y, a = job["yaw"], job["tilt"]
            panes = [
                {
                    "yaw": yaw,
                    "elevation": 90 - tilt,
                    "light": job["light"],
                    "return": ret,
                    "window": 0.008,
                    "extinction": 0.12,
                }
                for yaw, tilt in ((y - 180, a), (y, 0.1), (y, a))
            ]
            yield dict(
                panes=panes,
                metrics=dict(
                    score=utility([strength] * 4), **dict.fromkeys(OBJECTIVES, strength)
                ),
            )

    def probe(self, jobs):
        for job in jobs:
            # Coarse false rejection flips, remains ambiguous at 2x and passes at 4x.
            yield {
                "density": job["density"],
                "dx": 0.5,
                "dy": 0.5,
                "hits": 100,
                "direct": 1,
                "window": 0.01,
                "return": 0.683 if job["density"] == 48 else 0.684,
            }


class CutTests(unittest.TestCase):
    def test_design_and_budget(self):
        for profile, designs, arcs, paths in (
            ("smoke", 4, 56, 1161216),
            ("pilot", 9, 1008, 30965760),
            ("work", 16, 8832, 2930245632),
        ):
            m = manifest(profile)
            rows = cuts.plan(m)
            self.assertEqual(sum(v["arcs"] for v in rows), arcs)
            self.assertEqual(sum(v["paths"] for v in rows), paths)
            pool = dict(cuts.candidates(m))
            for name in ("oec-5375", "oec-steep", "oec-n2"):
                self.assertEqual(pool[name], list(m["anchors"][name]))
            self.assertEqual(len({(g[2], g[4]) for g in pool.values()}), designs)
            self.assertEqual(len({(g[0], g[1], g[3], g[5]) for g in pool.values()}), 1)
            self.assertEqual(
                len(m["cuts"]["lower"]) * len(m["cuts"]["pavilion_offsets"]), designs
            )
            a, b = pool["oec-5375"], pool["oec-steep"]
            paths_seen, waves_seen, offsets = set(), set(), set()
            for stage, n in m["cuts"]["draws"].items():
                for draw in range(n + 1):
                    d, x = cuts.perturb(m, stage, draw, a)
                    e, y = cuts.perturb(m, stage, draw, b)
                    self.assertEqual(d, e)
                    self.assertEqual(any(d), draw > 0)
                    self.assertTrue(
                        all(
                            abs(delta) <= half
                            for delta, half in zip(d, m["cuts"]["half_widths"])
                        )
                    )
                    if draw:
                        self.assertNotIn(tuple(d), offsets)
                        offsets.add(tuple(d))
                    for p, q in zip(
                        cuts.requests(m, stage, draw, x),
                        cuts.requests(m, stage, draw, y),
                        strict=True,
                    ):
                        for k, seen in (
                            ("seed", paths_seen),
                            ("wavelength-seed", waves_seen),
                        ):
                            self.assertEqual(p[k], q[k])
                            self.assertNotIn(p[k], seen)
                            seen.add(p[k])

    def test_replay_and_selection(self):
        m = manifest()
        rig = Rig(m)
        t = {k: [] for k in cuts.TABLES}
        with patch.object(cuts.directions, "batches", Rig.probe):
            cuts.run(rig, t, lambda: None)
        cuts.validate(json.loads(encode(m)), json.loads(encode(t)))
        # Four designs, four unique poses per control, two levels. The geometric
        # controls are cached once, whereas each stage uses independent spectra.
        self.assertEqual(len(t["probes"]), 32)
        self.assertEqual(len(t["cut_records"]), 56)
        self.assertEqual(len(rig.streams), 14)
        self.assertEqual({p["stage"] for p in t["probes"]}, {"train"})
        for stage in cuts.STAGES:
            rows = [r for r in t["cuts"] if r["stage"] == stage]
            (nominal,) = [r for r in rows if r["nominal_pick"]]
            (robust,) = [r for r in rows if r["robust_pick"]]
            self.assertEqual(nominal["name"], "oec-5375")
            self.assertEqual(robust["name"], "oec-steep")
            self.assertEqual(robust["yield_delta"], 1 if stage == "train" else -1)
            self.assertTrue(robust["nominal_pass"])
            self.assertLess(robust["score_delta"], 0)
        for table, key, value in (
            ("cuts", "robust_pick", True),
            ("cut_records", "wave_seed", 0),
            ("cut_draws", "geometry", []),
            ("probes", "density", 1),
            ("probes", "probe_key", "bad"),
        ):
            bad = copy.deepcopy(t)
            bad[table][0][key] = value
            with self.assertRaises(ValueError):
                cuts.validate(m, bad)
        for table in ("cut_records", "probes"):
            bad = copy.deepcopy(t)
            bad[table].pop()
            with self.assertRaises(ValueError):
                cuts.validate(m, bad)

    def test_unresolved_grid_and_resolved_failure(self):
        v = dict(ret=[0.679, 0.683, 0.6801], win=[0.01, 0.009, 0.01], dark=0.12)
        data = (
            list(protocol.STEEP),
            [0] * 6,
            [dict(role="score", score=0.55)],
            {(25, 8): v},
        )
        row = cuts._draw("oec-steep", "train", 1, data)
        self.assertEqual(row["status"], "unresolved")
        self.assertFalse(row["passed"])
        self.assertFalse(row["return_fail"])
        v["dark"] = 0.40
        row = cuts._draw("oec-steep", "train", 1, data)
        self.assertEqual(row["status"], "fail")
        self.assertTrue(row["extinction_fail"])
        cfg = cuts.settings("work")
        self.assertTrue(cuts._trigger(cfg, dict(ret=[0.71], win=[0.019])))
        self.assertTrue(cuts._trigger(cfg, dict(ret=[0.674], win=[0.011])))
        self.assertFalse(cuts._trigger(cfg, dict(ret=[0.71], win=[0.011])))


if __name__ == "__main__":
    unittest.main()
