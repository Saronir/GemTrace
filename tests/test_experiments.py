"""Independent checks of the released optical study and camera API."""

import argparse
import base64
import csv
import json
import math
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import camera
import viewer

BINARY = ROOT / "build" / "gemtrace"
DATA = json.loads((camera.ROOT / "bench.json").read_text())


class OpticalExperiments(unittest.TestCase):
    def test_recompute_held_out_error(self):
        rows = DATA["plate"]
        self.assertEqual({r["stone"] for r in rows}, set(camera.stones()))
        training = [r["photo"] for r in rows if r["split"] == "calibration"]
        self.assertEqual(len(training), 10)
        for x, col in zip(DATA["pooled"], zip(*training)):
            self.assertAlmostEqual(x, statistics.mean(col))
        errors = []
        for row in rows:
            self.assertEqual(len(base64.b64decode(row["thumbnail"])), 96 * 96 * 4)
            self.assertLess(row["closure"], 0.001)
            for bands, value, target in zip(row["basis"], row["model"], row["photo"]):
                self.assertAlmostEqual(math.fsum(x * y for x, y in zip(bands, DATA["lighting"])), value)
                if row["split"] == "test":
                    errors.append(abs(value - target))
        self.assertEqual(len(errors), 18 * 9)
        self.assertAlmostEqual(statistics.mean(errors), 0.04835950945)

    def test_dome_assignments(self):
        dome = DATA["dome"]
        a, b = [[p for p in dome[key] if math.hypot(*p) >= 100] for key in ("observed", "model")]
        self.assertEqual((len(a), len(b)), (68, 82))
        for score in dome["scores"]:
            pairs = score["pairs"]
            self.assertEqual(score["matched"], len(pairs))
            self.assertEqual(len({i for i, j in pairs}), len(pairs))
            self.assertEqual(len({j for i, j in pairs}), len(pairs))
            self.assertTrue(all(math.dist(a[i], b[j]) <= score["radius"] + 0.0001 for i, j in pairs))
            self.assertAlmostEqual(score["f1"], 2 * len(pairs) / (len(a) + len(b)))

    def test_camera_validation(self):
        request = {"stone": "RD01", "nm": 550, "hood": 15, "grid": 1}
        for change in [
            {"nm": 350},
            {"grid": True},
            {"stone": "RD45"},
            {"hood": 50},
            {"filename": "X"},
            {"geometry": {}},
            {"geometry": dict(camera.stones()["RD01"], table=float("nan"))},
        ]:
            with self.assertRaises(ValueError):
                camera.live(BINARY, {**request, **change})
        with camera.LIMIT, self.assertRaisesRegex(ValueError, "running"):
            camera.live(BINARY, request)
        custom = dict(camera.stones()["RD01"], table=0.55)
        result = camera.live(BINARY, dict(request, geometry=custom))
        self.assertEqual(result["geometry"], custom)
        self.assertEqual(len(result["pixels"]), 96 * 96)
        self.assertLess(result["camera"]["residual"], 0.001)

    def test_bad_camera_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "test.json"
            p.with_name("test-basis.csv").write_text(
                "coverage,hood,sky,horizon,ground,residual\n1,0,0,0,0,0\n"
            )
            with self.assertRaises(ValueError):
                list(camera.pixels(p))

    def test_spectral_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            arg = [
                BINARY,
                "spectrum",
                "--material",
                "moissanite-6h",
                "--birefringence",
                "uniaxial",
                "--wavelengths",
            ]
            subprocess.run([*arg, "435.8,589,650.9"], cwd=tmp, check=True, capture_output=True)
            with (Path(tmp) / "material.csv").open() as stream:
                points = list(csv.DictReader(stream))
            self.assertEqual([float(p["wavelength_nm"]) for p in points], [435.8, 589, 650.9])
            self.assertAlmostEqual(float(points[1]["n_e"]), 2.6900291717)
            for value in ["435,abc", "nan", "100,550", "550,,650"]:
                self.assertNotEqual(
                    subprocess.run([*arg, value], cwd=tmp, check=False, capture_output=True).returncode, 0
                )

    def test_stale_auto_detected_renderer(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(viewer, "ROOT", Path(tmp)):
            hip = Path(tmp) / "build-hip" / "gemtrace"
            cpu = Path(tmp) / "build" / "gemtrace"
            for exe in (hip, cpu):
                exe.parent.mkdir()
                exe.touch()

            def result(cmd, **kw):
                version = viewer.VERSION if cmd[0] == str(cpu) else "0.9.0"
                return subprocess.CompletedProcess(cmd, 0, "GemTrace " + version)

            with patch.object(subprocess, "run", side_effect=result):
                self.assertEqual(viewer.find_binary(None), cpu.resolve())
                self.assertEqual(viewer.find_binary(hip), hip.resolve())
                cpu.unlink()
                with self.assertRaisesRegex(ValueError, "0.9.0"):
                    viewer.find_binary(None)

    def test_offline_document(self):
        doc = camera.document()
        self.assertNotIn("__GEMTRACE_TOKEN__", doc)
        self.assertNotIn("__BENCH__", doc)
        self.assertEqual(DATA["version"], "0.25.0")  # Archived calibration, unchanged.
        current = camera.document(json.dumps(dict(DATA,version=viewer.VERSION)))
        self.assertIn(viewer.VERSION, current)
        with self.assertRaises(ValueError):
            camera.document('{"version":"0.9.0"}')


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", type=Path, default=BINARY)
    args, remaining = parser.parse_known_args()
    BINARY = args.binary.resolve()
    unittest.main(argv=[sys.argv[0], *remaining], verbosity=2)
