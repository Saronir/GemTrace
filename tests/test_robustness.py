"""Regression contracts for v0.25. Set GEMTRACE_BINARY to test a different build."""

import json
import math
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from tools import viewer
from tools.research.estimators import Arc
from tools.research.firelab.capture import launch, reduce_record
from tools.research.firelab.protocol import ROOT
from tools.research.robustness import optics as o
from tools.research.robustness import protocol as p
from tools.research.robustness import view

BIN = Path(os.getenv("GEMTRACE_BINARY", "build/gemtrace")).resolve()


def spec(profile="smoke"):
    return p.manifest(profile, 2501, "example")


class Protocol(unittest.TestCase):
    def test_frozen_design(self):
        m = spec("night")
        n = p.plan(m)
        self.assertEqual(
            (n["arcs"], n["paths"], n["grids"], n["probes"]),
            (15102, 29061365760, 3504, 91514880),
        )
        self.assertIn(22.5, m["yaws"]["audit"])
        self.assertIn(25, m["yaws"]["select"])
        self.assertEqual(m["settings"]["lengths"][0], 0.3)
        self.assertTrue(set(m["settings"]["lengths"]).issubset(m["settings"]["fixed"]))
        for profile, s in p.PROFILES.items():
            m = spec(profile)
            self.assertFalse(set(m["yaws"]["audit"]) & set(m["yaws"]["select"]))
            self.assertIn(s.grid // s.width, (2, 4, 8))
            for level in range(s.levels):
                self.assertEqual(
                    s.width**2 * s.cell_budget,
                    (s.width << level) ** 2 * (s.cell_budget // 4**level),
                )
            for b in s.fire:
                for r in m["horizons"]:
                    tasks = p.target_chunks(b * r)
                    self.assertEqual(sum(tasks), b * r)
                    self.assertTrue(all(n % 8 == 0 and 0 < n <= 8192 for n in tasks))

    def test_invalid(self):
        for field, blur in ((4, 0), (61, 0), (30, -1), (float("nan"), 5), (30, 301)):
            with self.assertRaises(ValueError):
                p.manifest("night", 1, None, field, blur)
        for field in ("fov", "detector-fwhm"):
            for v in (-1, float("inf"), False, "20"):
                with self.assertRaises(ValueError):
                    viewer.validate_study("analyze", {"study": {field: v}})
        opts = viewer.validate_study(
            "optimize", {"study": {"fov": 18, "detector-fwhm": 12}}
        )[1]
        self.assertEqual((opts["fov"], opts["detector-fwhm"]), (18, 12))

    def test_quadrature_limit(self):
        with self.assertRaisesRegex(ValueError, "finest grid"):
            p.manifest("night", 2501, None, 5.0, 300.0)
        self.assertEqual(
            p.manifest("night", 2501, None, 5.0, 0.0)["psfs"], (0.0, 60.0, 120.0)
        )

    def test_review_checksums(self):
        from zipfile import ZipFile

        from tools.research.engine import digest
        from tools.research.firelab.protocol import encode
        from tools.research.robustness.__main__ import TABLES, package_review

        with TemporaryDirectory() as td:
            root = Path(td) / "study"
            root.mkdir()
            with self.assertRaisesRegex(ValueError, "incomplete"):
                package_review(root)
            (root / ".stability.lock").touch()
            manifest = encode(spec()).encode()
            (root / "manifest.json").write_bytes(manifest)
            (root / "progress.json").write_text('{"phase":"verified"}')
            files = {
                name: digest(b"sample")
                for name in (
                    "summary.json",
                    "report.html",
                    "captures.csv",
                    *(n + ".csv" for n in TABLES),
                )
            }
            for name in files:
                (root / name).write_bytes(b"sample")
            (root / "extra.txt").write_text("excluded")
            (root / "complete.json").write_text(
                encode({"manifest": digest(manifest), "files": files})
            )
            with ZipFile(package_review(root)) as z:
                self.assertIsNone(z.testzip())
                self.assertNotIn("extra.txt", z.namelist())
                self.assertIn("forecasts.csv", z.namelist())
            (root / "fire.csv").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Changed output"):
                package_review(root)

    def test_synthetic_power(self):
        for power in (0.5, 1, 0.7):
            for n in (32, 8192):
                for ratio in p.HORIZONS:
                    f = lambda k, power=power: 0.003 + 0.5 * k ** (-power)
                    self.assertAlmostEqual(
                        f(n) + o.multiplier(ratio, power) * (f(n) - f(n / 2)),
                        f(n * ratio),
                    )
        self.assertAlmostEqual(o.multiplier(2), 1 / math.sqrt(2))
        self.assertAlmostEqual(o.multiplier(32), 1.987436867, places=8)
        self.assertAlmostEqual(o.multiplier(math.inf), 1 + math.sqrt(2))
        self.assertRaises(ValueError, o.multiplier, 0)
        rows = [{"name": "a", "base": 4, "target": 2, "estimate": i} for i in (1, 3)]
        v = o.summarize(rows, ["name"])[0]
        self.assertEqual(
            (v["bias"], v["se"], v["rmse"], v["paired_mse_delta"]), (0, 1, 1, -3)
        )

    def test_motion_pairing(self):
        arc = Arc(np.array([[0, 1, 1], [1, 1, 1], [2, 1, 1]]), 2)
        z = np.ones((3, 6))
        fields = [z, z, 2 * z, 2 * z]
        self.assertEqual(o.estimate_motion(arc, fields, True, True), (0, 0, 0))
        self.assertAlmostEqual(o.estimate_motion(arc, fields, False, True)[0], 1 / 3)
        z[:, 1] = [1, 2, 4]
        self.assertAlmostEqual(o.estimate_motion(arc, [z] * 4, False, False)[0], 1 / 3)

    def test_panel_order(self):
        panel = [
            {
                "name": name,
                "method": "pool",
                "spp": 32,
                "trial": 0,
                "coupling": "independent",
                "tilt": t,
                "target": ref if t else 0,
                "estimate": value if t else 0.25,
            }
            for t in (0, 1)
            for name, ref, value in [("a", 0.1, 0.3), ("b", 0.2, 0.3), ("c", 0.4, 0.1)]
        ]
        item = o.motion_order(panel)[0]
        self.assertEqual(
            (item["pairs"], item["ties"], item["inversions"], item["above_stationary"]),
            (3, 1, 2, 2),
        )

    def test_complete_example(self):
        with TemporaryDirectory() as td:
            self.assertEqual(view.current(Path(td))["status"], "waiting")
        d = json.loads((ROOT / "tools/reference/robustness.json").read_text())
        self.assertEqual(d["status"], "complete")
        self.assertEqual(d["protocol"]["version"], "0.25.0")  # Keep the historical fixture provenance.
        self.assertEqual(d["plan"], p.plan(d["protocol"]))
        self.assertEqual(len(d["checks"]), 12)
        self.assertLess(d["counts"]["max_fire_error"], 2e-12)
        self.assertTrue(
            all(
                r["estimate"] == 0
                for r in d["motion"]
                if r["tilt"] == 0 and r["coupling"] == "shared"
            )
        )
        finalists = [r for r in d["decisions"] if r["scope"] == "overall"]
        self.assertEqual(len(finalists), 2)
        for r in finalists:
            self.assertEqual(
                r["eligible"],
                all(
                    r[k]
                    for k in (
                        "direction_select",
                        "direction_audit",
                        "selected_pass",
                        "audit_pass",
                    )
                ),
            )
        self.assertTrue(d["motion_order"])
        a = view.document({"protocol": {"name": "</script><img>"}})
        self.assertNotIn("</script><img>", a)


@unittest.skipUnless(BIN.is_file(), "Build the CPU executable first")
class Native(unittest.TestCase):
    def test_window_counterexample(self):
        def native(yaw, n=384, dx=0.5, dy=0.5):
            g = p.ANCHORS["oec-r5"]
            args = dict(
                cut="old-european",
                density=n,
                diameter=6.5,
                yaw=yaw,
                elevation=82,
                table=g[0],
                crown=g[1],
                pavilion=g[2],
                culet=g[3],
                girdle=g[5],
                **{"lower-half": g[4], "phase-x": dx, "phase-y": dy},
            )
            cmd = [
                BIN,
                "direction",
                *[v for k, x in args.items() for v in ("--" + k, str(x))],
            ]
            return json.loads(subprocess.check_output(cmd))

        z = native(22.5)
        self.assertEqual((z["direct"], z["hits"]), (1742, 86060))
        self.assertLess(native(25)["window"], 0.02)
        shifted = [native(22.5, 192, *xy) for xy in p.SHIFTS]
        for k in ("hits", "direct"):
            self.assertEqual(sum(r[k] for r in shifted), z[k])
        self.assertNotEqual(
            subprocess.run(
                [BIN, "direction", "--phase-x", "1"], check=False, capture_output=True
            ).returncode,
            0,
        )

    def test_detector_and_tilt(self):
        x = p.flags(spec(), "oec-r5", "studio", 12, 8, "test", tilt=4, blur=0)
        d = launch(BIN, x)
        blur = launch(BIN, {**x, "detector-fwhm": 300})
        self.assertNotEqual(d["linear"], blur["linear"])
        self.assertEqual(
            reduce_record(d)["directional"], reduce_record(blur)["directional"]
        )
        self.assertLess(reduce_record(blur)["reconstruction"], 1e-12)
        self.assertAlmostEqual(
            blur["report"]["detector"]["pitch_arcmin"], p.pitch(30, 12)
        )
        x.pop("fov")
        result = launch(BIN, {**x, "detector-pitch": 60})
        self.assertAlmostEqual(result["report"]["detector"]["pitch_arcmin"], 60)
        with self.assertRaises(ValueError):
            launch(BIN, {**x, "detector-pitch": 60, "fov": 10})

    def test_interrupted(self):
        with TemporaryDirectory() as td:
            cmd = [
                sys.executable,
                "-m",
                "tools.research.robustness",
                "run",
                "--profile",
                "smoke",
                "--out",
                td,
                "--binary",
                str(BIN),
                "--hours",
                "1e-9",
                "--jobs",
                "2",
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            self.assertEqual(view.current(Path(td))["status"], "paused")
            q = subprocess.run(
                cmd + ["--blur", "50"], check=False, capture_output=True, text=True
            )
            self.assertIn("Manifest mismatch", q.stderr)
            self.assertNotEqual(q.returncode, 0)
            with self.assertRaises(subprocess.CalledProcessError):
                subprocess.run(
                    [*cmd[:3], "verify", "--out", td], capture_output=True, check=True
                )


if __name__ == "__main__":
    unittest.main()
