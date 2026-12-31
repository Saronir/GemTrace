"""End-to-end invariants for the adaptive directional certification suite."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import subprocess
import unittest

from tools.research.certification import directions as d, protocol as p, view
from tools.research.certification.__main__ import Experiment, package_review
from tools.research.engine import digest
from tools.research.firelab.protocol import ROOT, encode

BINARY = Path(os.environ.get("GEMTRACE_BINARY", str(ROOT / "build/gemtrace"))).resolve()


class Plan(unittest.TestCase):
    def test_frozen_panel(self):
        a = p.manifest("audit", 2601, "test")
        w = p.manifest("work", 2601, "test")
        self.assertEqual(p.plan(a)["views"], 95)
        self.assertEqual(p.plan(a)["stages"][0]["paths"], 63037440)
        self.assertEqual(p.plan(w)["views"], 475)
        self.assertEqual(p.plan(w)["paths"], 21840814080)
        self.assertEqual(len({(y, t) for _, y, t in p.poses(a)}), 95)
        self.assertEqual(
            Counter(k for k, _, _ in p.poses(a)), {"select": 50, "audit": 45}
        )
        self.assertEqual(a["anchors"]["oec-5375"], (*p.N2[:4], 0.5375, 0.03))
        for point in p.poses(a):
            x = p.exposures(a, "oec-5375", *point)
            self.assertEqual(x, p.exposures(w, "oec-5375", *point))
            self.assertEqual(len(x), 3)
            y = p.exposures(a, "oec-5375", *point, True)
            self.assertTrue(
                all(
                    b["seed"] != c["seed"] and b["spp"] * 4 == c["spp"]
                    for b, c in zip(x, y, strict=True)
                )
            )
        for args in [(0, 30, 60), (1, float("nan"), 60), (1, 30, 0), (1, 5, 300)]:
            with self.assertRaises(ValueError):
                p.manifest("work", args[0], "test", *args[1:])

    def test_guard_and_ties(self):
        margins = p.manifest("audit", 2601, None)["margins"]

        def needs(ret, win, peak=0.013):
            return d.triggered(
                dict(ret=ret, win=win, low_phase=0.71, high_phase=0.012),
                (0.706, peak),
                margins,
            )

        self.assertEqual(needs([0.72, 0.71], [0.011, 0.012]), (False, False))
        self.assertEqual(needs([0.72, 0.706], [0.011, 0.013]), (True, True))
        self.assertEqual(
            needs([0.682, 0.6801], [0.0191, 0.0199], 0.02007), (True, True)
        )
        self.assertEqual(needs([0.675, 0.71], [0.0203, 0.012]), (True, True))
        self.assertEqual(needs([0.72, 0.71], [0, 0], 0), (False, False))
        self.assertEqual(d.decide([0.6811, 0.6821], [0.010, 0.011], [0.12])[0], "pass")
        self.assertEqual(d.decide([0.678, 0.6781], [0.010, 0.011], [0.05])[0], "fail")
        self.assertEqual(
            d.decide([0.68, 0.6801], [0.010, 0.011], [0.05])[0], "unresolved"
        )
        self.assertEqual(
            d.decide([0.72, 0.721], [0.02024, 0.020258], [0.05]), ("fail", "window")
        )
        self.assertEqual(
            d.decide([0.72, 0.721], [0.019, 0.0201], [0.05])[0], "unresolved"
        )
        self.assertEqual(
            d.decide([0.72, 0.721], [0.010, 0.011], [0.38, 0.37]),
            ("fail", "extinction"),
        )
        self.assertEqual(
            d.decide([0.72, 0.721], [0.010, 0.011], [0.35, 0.34])[0], "unresolved"
        )

    def test_monitor_and_incomplete_pack(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(view.current(root)["status"], "waiting")
            with self.assertRaises(ValueError):
                package_review(root)
            with self.assertRaises(ValueError):
                view.current(root, "../")
            (root / "summary.json").write_text('{"protocol":{"schema":"robustness-1"}}')
            with self.assertRaises(ValueError):
                view.current(root)
        self.assertIn("certification", view.document({"test": "</script>"}).lower())
        self.assertNotIn('{"test":"</script>"}', view.document({"test": "</script>"}))

    def test_bundled_audit(self):
        data = view.current(sample="audit")
        m = data["protocol"]
        self.assertEqual(
            (m["version"], m["profile"], data["status"]),
            ("0.26.0", "audit", "complete"),
        )
        self.assertEqual(len(data["angles"]), 95)
        self.assertEqual(sum(x["views"] for x in data["checks"]), 95)
        self.assertEqual(data["counts"]["grids"], len(data["probes"]))
        self.assertEqual(
            data["counts"]["probes"], sum(x["density"] ** 2 for x in data["probes"])
        )
        self.assertEqual(data["plan"], p.plan(m))
        for x in data["checks"]:
            group = [r for r in data["angles"] if r["split"] == x["split"]]
            self.assertEqual(x["passed"], all(r["status"] == "pass" for r in group))
            self.assertEqual(x["min_return"], min(r["min_return"] for r in group))
            self.assertEqual(x["window"], max(r["window"] for r in group))
            self.assertEqual(
                x["max_extinction"], max(r["max_extinction"] for r in group)
            )
        for y, ret in [
            (7.5, 0.6828703152535756),
            (17.5, 0.6831299816863602),
            (22.5, 0.6830041137879836),
        ]:
            (row,) = [
                r
                for r in data["probes"]
                if r["yaw"] == y and r["tilt"] == 0.1 and r["density"] == 384
            ]
            self.assertAlmostEqual(row["return"], ret, places=10)


@unittest.skipUnless(BINARY.is_file(), "Build the CPU renderer first")
class Native(unittest.TestCase):
    def test_full_transport_partition_and_tampering(self):
        with TemporaryDirectory() as temp:
            m = p.manifest("smoke", 2601, digest(BINARY.read_bytes()))
            args = ("oec-5375", 7.5, 0.1)
            with Experiment(Path(temp), m, BINARY, 2, None, budget=p.plan(m)) as db:
                group = list(d.batches(db, d.baseline(m, *args)))
                merged = d.combine(group)
                x = d.request(m, *args, 48)
                full = d.grid(db, x)
                self.assertEqual(
                    (merged["direct"], merged["hits"]), (full["direct"], full["hits"])
                )
                self.assertAlmostEqual(merged["return"], full["return"], places=12)
                group[2]["hits"] += 1
                with self.assertRaisesRegex(ValueError, "partition"):
                    d.combine(group)
                path = db.root / "directions" / (db.key(x) + ".json")
                row = json.loads(path.read_bytes())
                row["result"]["return"] += 0.01
                path.write_text(encode(row))
                with self.assertRaisesRegex(ValueError, "Corrupt"):
                    d.grid(db, x)
                path.unlink()
                db.verify = True
                with self.assertRaisesRegex(ValueError, "Missing"):
                    d.grid(db, x)
                db.verify = False
                with self.assertRaisesRegex(ValueError, "transport"):
                    d.grid(db, dict(x, transport="unrecognized"))


if __name__ == "__main__":
    unittest.main()
