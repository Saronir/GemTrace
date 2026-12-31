"""Release-level checks for the locked-pair protocol, viewer and launcher."""

from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest

from tools.research.paired import protocol, view
from tools.research.certification.protocol import N2, STEEP
from tools.research.engine import VERSION
from tools.research.firelab.protocol import ROOT, encode


class PairedProtocol(unittest.TestCase):
    def test_registered_profiles(self):
        self.assertEqual(VERSION, "0.30.0")
        self.assertEqual(protocol.ANCHORS, {"oec-n2": N2, "oec-steep": STEEP})
        goals = {
            "smoke": (468, 10119168),
            "pilot": (5668, 368799744),
            "overnight": (98544, 29536026624),
        }
        for name, target in goals.items():
            m = protocol.manifest(name, 2901, "cpu")
            plan = protocol.plan(m)
            self.assertEqual((plan["arcs"], plan["paths"]), target)
            for k in ("fire", "movie"):
                self.assertEqual(set(m[k]["names"]), set(protocol.ANCHORS))
            self.assertEqual(encode(m), encode(protocol.manifest(name, 2901, "cpu")))
        self.assertEqual((plan["grids"], plan["probes"]), (1152, 42467328))
        self.assertEqual(m["decision"]["indifference"], 0.001)
        self.assertEqual(m["movie"]["angles"]["inside"][-1], 7.75)
        self.assertGreater(m["movie"]["angles"]["stress"][0], 8)
        for x in (True, 0, -1, 2**52, 1.5):
            with self.assertRaises(ValueError):
                protocol.manifest("overnight", x, None)
        for profile in ("work", "search", ""):
            with self.assertRaises(ValueError):
                protocol.manifest(profile, 2901, None)

    def test_registered_tables(self):
        names = []
        for stage in protocol.stages():
            self.assertTrue(set(stage.RAW) <= set(stage.TABLES))
            names.extend(stage.TABLES)
        self.assertEqual(len(set(names)), len(names))
        d = view.current(sample="smoke")
        self.assertEqual(d["status"], "complete")
        self.assertEqual(d["protocol"]["version"], "0.29.0")  # Archived smoke example.
        self.assertEqual(d["counts"]["arcs"], 444)
        self.assertTrue(d["counts"]["max_fire_error"] < 1e-12)
        self.assertEqual(set(d["protocol"]["anchors"]), set(protocol.ANCHORS))
        for stage in protocol.stages():
            for key in stage.TABLES:
                if key in stage.RAW:
                    self.assertNotIn(key, d)
                else:
                    self.assertTrue(d[key])
        html = view.document(d)
        for token in (
            "__LOCAL__",
            "__DATA__",
            "__EVIDENCE__",
            "__JS__",
            "__CSS__",
            "__X_DECIMALS__",
        ):
            self.assertNotIn(token, html)
        self.assertIn("const live=false", html)

    def test_previous_bench_report_is_readable(self):
        from tools import camera
        for v in ("0.28.0", "0.29.0", VERSION):
            self.assertIn(v, camera.document(json.dumps({"version": v})))

    def test_live_source_is_scoped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(view.current(root)["status"], "waiting")
            with self.assertRaises(ValueError):
                view.current(root, "../../private")
            (root / "summary.json").write_text(
                json.dumps({"protocol": {"schema": "focus-1"}})
            )
            with self.assertRaises(ValueError):
                view.current(root)
            self.assertNotIn(
                "</script><img", view.document({"status": "</script><img"})
            )

    def test_lightweight_cli_and_launcher(self):
        s = subprocess.check_output(
            [sys.executable, "-S", "-m", "tools.research.paired", "plan"],
            cwd=ROOT,
            text=True,
        )
        self.assertIn("29,536,026,624", s)
        if os.name == "posix" and Path("/bin/bash").exists():
            env = {k: v for k, v in os.environ.items() if not k.startswith("GEMTRACE_")}
            env.update(GEMTRACE_PROFILE="pilot", GEMTRACE_PYTHON=sys.executable)
            cmd = ["bash", "examples/paired-overnight.sh", "plan"]
            self.assertIn(
                "368,799,744",
                subprocess.check_output(cmd, cwd=ROOT, env=env, text=True),
            )
            bad = subprocess.run(
                [*cmd, "--out", "x"], cwd=ROOT, env=env, capture_output=True
            )
            self.assertNotEqual(bad.returncode, 0)

    def test_source_of_previous_evidence(self):
        e = json.loads((ROOT / "tools/reference/evidence28.json").read_text())
        r = e["pooling"]
        self.assertEqual(len(r), 6)
        self.assertTrue(all(x["score_first"] > x["pool_first"] for x in r))
        gain = sum(x["score_first"] for x in r) / sum(x["pool_first"] for x in r) - 1
        self.assertAlmostEqual(gain, 0.1422, places=4)
        self.assertTrue(e["utility"][-1]["lo"] < 0 < e["utility"][-1]["hi"])
        self.assertEqual(e["returns"][-1]["wins"], 32)


if __name__ == "__main__":
    unittest.main()
