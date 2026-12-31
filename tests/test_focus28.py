"""Contracts between the four 0.28 studies, UI, release examples and budgets."""

import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import stdev

from tools import viewer
from tools.research.focus import protocol as f, view, transport as tr, influence, cuts
from tools.research.certification import protocol as cert
from tools.research.firelab.protocol import ROOT


class Focus(unittest.TestCase):
    def test_frozen_design_and_probe_limits(self):
        m = f.manifest("work", 2801, None)
        self.assertEqual(m["version"], "0.30.0")
        c = f.plan(m)
        self.assertEqual(
            (c["arcs"], c["paths"], c["grids"]), (43470, 12025540608, 8832)
        )
        self.assertEqual(len(list(cuts.candidates(m))), 16)
        self.assertLess(f.plan(f.manifest("pilot", 2801, None))["paths"], c["paths"])
        self.assertEqual(tuple(dict(cuts.candidates(m))["oec-steep"]), cert.STEEP)
        for name in ("steep", "n2", "p093"):
            z = cert.manifest(name, 2801, None)
            self.assertEqual(z["anchors"], {"oec-" + name: m["anchors"]["oec-" + name]})
            self.assertEqual(cert.plan(z)["views"], 95)
            self.assertEqual(len(list(cert.poses(z))), 95)
        for seed in (0, 2**52, True, 1.0):
            with self.assertRaises(ValueError):
                f.manifest("work", seed, None)
        cmd = [sys.executable, "-S", "-m", "tools.research.focus", "plan"]
        self.assertIn(
            "12,025,540,608", subprocess.check_output(cmd, text=True, cwd=ROOT)
        )

    def test_exact_render_presets(self):
        import os
        import shutil
        import shlex

        if not shutil.which("bash") or not Path("/bin/echo").is_file():
            self.skipTest("Bash release example")
        env = dict(os.environ)
        for k in ("GEMTRACE_SPP", "GEMTRACE_SIDE", "GEMTRACE_OEC"):
            env.pop(k, None)
        env["GEMTRACE_BINARY"] = "/bin/echo"
        with tempfile.TemporaryDirectory() as d:
            for code in ("steep", "p093", "n2", "5375"):
                if code != "steep":
                    env["GEMTRACE_OEC"] = code
                output = Path(d) / "view.png"
                cmd = ["bash", "examples/render-oec-steep.sh", str(output)]
                a = shlex.split(
                    subprocess.check_output(cmd, cwd=ROOT, env=env, text=True)
                )
                self.assertEqual(a[0], "render")
                keys = ("table", "crown", "pavilion", "culet", "lower-half", "girdle")
                self.assertEqual(
                    tuple(float(a[a.index("--" + k) + 1]) for k in keys),
                    tuple(f.ANCHORS["oec-" + code]),
                )
                self.assertEqual(
                    [a[a.index("--" + k) + 1] for k in ("width", "height", "spp")],
                    ["512", "512", "2048"],
                )

    def test_common_streams_for_trials_only(self):
        m = f.manifest("work", 2821, None)

        def job(role, i, policy, level=128):
            return tr.request(m, "oec-steep", "studio", role, i, level, policy, level)

        def seeds(x):
            return x["seed"], x["wavelength-seed"]

        self.assertEqual(
            seeds(job("trial", 0, "standard")), seeds(job("trial", 0, "keep-tir"))
        )
        b = {
            seeds(job(role, i, "standard"))
            for role in ("calibration", "reference", "trial")
            for i in range(8)
        }
        self.assertEqual(len(b), 24)
        self.assertEqual(job("reference", 0, "standard")["influence"], "off")
        self.assertEqual(job("trial", 0, "standard")["influence"], "on")
        case = m["influence"]["cases"][0]
        self.assertNotIn(seeds(influence.request(m, case, "standard")), b)
        self.assertEqual(tr.matched_spp(128, 1.18), 112)
        self.assertEqual(tr.matched_spp(8, 4), 8)
        self.assertEqual(tr.matched_spp(32, 0.9), 32)
        with self.assertRaises(ValueError):
            tr.matched_spp(32, float("nan"))

    def test_paired_cost_and_undefined_ratios(self):
        r = []
        for i, (a, b) in enumerate(((0, 1), (0, 2), (3, 4))):
            for j, v in enumerate([a, b]):
                r.append(
                    dict(
                        repeat=i,
                        arm=tr.POLICIES[j],
                        fire=v,
                        spp=16,
                        surface_hits=100 + 20 * j,
                        render_seconds=2,
                    )
                )
        s = tr.summarize(
            r, dict(name="test", light="studio", fire=1), 16, "keep-tir", "fire"
        )
        self.assertAlmostEqual(s["hit_ratio"], 1.2)
        self.assertAlmostEqual(s["delta"], 4 / 3)
        self.assertAlmostEqual(s["se"], stdev([1, 2, 1]) / math.sqrt(3))
        self.assertAlmostEqual(s["rmse"], math.sqrt(10 / 3))
        self.assertEqual(s["leave_count"], 2)
        for v in r:
            v["fire"] = 1
        s = tr.summarize(
            r, dict(name="test", light="studio", fire=1), 16, "keep-tir", "fire"
        )
        self.assertIsNone(s["sd_ratio"])
        self.assertIsNone(s["rmse_ratio"])
        self.assertIsNone(s["leave_low"])

    def test_fresh_and_replayed_csv_headers(self):
        from tools.research.firelab.capture import csv_text

        d = dict(
            share=0.25,
            changed_pixels=1,
            dark_flips=3,
            interior_pixels=4,
            omitted_brightness=0.75,
            omitted_fire=0,
            omitted_motion=0,
            omitted_extinction=0,
            effective_paths=4,
            squared_share_sum=0.25,
        )

        def export(fields):
            pane = dict(
                brightness=1, fire=0, motion=0, extinction=0, tilt=2, influence=fields
            )
            return csv_text(
                list(tr.paths(dict(width=2, spp=8), dict(panes=[pane]), "k", {}))
            )

        self.assertEqual(export(d), export(json.loads(json.dumps(d, sort_keys=True))))

    def test_viewer_settings(self):
        req = {
            "parameters": {"cut": "old-european", "material": "diamond"},
            "study": {"frames": 3, "turn": 0, "path-study": "keep-tir"},
        }
        _, p = viewer.validate_study("analyze", req)
        self.assertEqual(
            [
                p[k]
                for k in ["roulette", "influence", "backend", "precision", "max-depth"]
            ],
            ["keep-tir", "on", "cpu", "double", 1024],
        )
        for edit in (
            {"turn": 1},
            {"frames": 1},
            {"path-study": "typo"},
            {"path-study": 1},
        ):
            with self.assertRaises(ValueError):
                viewer.validate_study(
                    "analyze", dict(req, study={**req["study"], **edit})
                )
        with self.assertRaises(ValueError):
            viewer.validate_study("analyze", dict(req, parameters={"backend": "hip"}))
        self.assertNotIn("roulette", viewer.validate_study("analyze", {})[1])
        with self.assertRaises(ValueError):
            view.current(sample="../secret")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(view.current(tmp)["status"], "waiting")

    def test_self_contained_example(self):
        d = view.current(sample="smoke")
        self.assertEqual(d["status"], "complete")
        self.assertEqual(len(d["cuts"]), 8)
        self.assertEqual(len(d["detector"]), 24)
        self.assertEqual(len(d["detector_pairs"]), 28)
        self.assertEqual(len(d["reference"]), 1)
        self.assertEqual(d["counts"]["arcs"], 154)
        self.assertEqual(len(d["stress"]), 2)
        a, b = d["stress"]
        self.assertEqual(
            (a["dark_flips"], a["interior_pixels"], a["omitted_extinction"]),
            (242, 308, 0),
        )
        self.assertLess(b["share"], 0.01)
        self.assertTrue(all(x["n"] == 3 for x in d["influence"]))
        html = view.document(dict(d, label="</script>"))
        for s in ("__JS__", "__CSS__", "__DATA__", "__LOCAL__", "__X_DECIMALS__"):
            self.assertNotIn(s, html)
        self.assertIn(r"\u003c/script>", html)
        self.assertIn("Detector array", html)


if __name__ == "__main__":
    unittest.main()
