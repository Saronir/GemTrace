"""Synthetic flash and radiometric interchange checks. No physical observations."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from tools.research.scintillation import flashes as f


def sequence():
    y = np.ones((9, 8, 8))
    y[2:5, 2:4, 2:4] = 7
    return y, np.arange(9, dtype=float) + 0.125


def settings():
    return dict(
        source="simulation",
        geometry=[0.48, 40.0, 39.5, 0.04, 0.5375, 0.03],
        light="studio",
        field_deg=30.0,
        yaw_deg=25.0,
        diameter_mm=6.5,
        speed_deg_s=8.0,
        exposure_s=0.0,
        fwhm_arcmin=60.0,
    )


class Tracks(unittest.TestCase):
    def test_constant_and_isolated(self):
        y, a = sequence()
        y[:, 2:4, 2:4] = 10
        y[:, :, 0] = np.nan
        for image in (y, np.zeros_like(y)):
            q, tracks = f.analyze(image, a)
            self.assertEqual((q["events"], q["frequency"], tracks), (0, 0, []))
            self.assertIsNone(q["duration"])
            self.assertIsNone(q["contrast"])
            json.dumps(q, allow_nan=False)
        y[3, 1, 6] = 12
        q, tracks = f.analyze(y, a)
        self.assertEqual((q["isolated"], tracks), (1, []))

    def test_peak_duration_and_scale(self):
        y, a = sequence()
        q, tracks = f.analyze(y, a, 2, 8)
        self.assertEqual((q["events"], q["onsets"], q["complete"]), (1, 1, 1))
        self.assertEqual((q["frequency"], q["rate_hz"]), (0.125, 1.0))
        self.assertAlmostEqual(q["area"], 4 / 64)
        self.assertAlmostEqual(q["contrast"], 0.75)
        self.assertAlmostEqual(q["intensity"], 7 / (1 + (3 / 8) * (4 / 64) * 6))
        self.assertEqual((q["duration"], q["duration_s"]), (3.0, 3 / 8))
        self.assertEqual((tracks[0]["start"], tracks[0]["end"]), (1.625, 4.625))
        for key in ("duration", "area", "intensity", "contrast", "frequency"):
            self.assertAlmostEqual(q[key], f.analyze(12 * y, a, speed=15)[0][key])
        self.assertEqual(f.analyze(y, a, threshold=9)[0]["events"], 0)
        json.dumps([q, tracks], allow_nan=False)

    def test_moving_diagonal_and_second_track(self):
        y, a = sequence()
        y[:] = 1
        for i in range(1, 6):
            y[i, i, i] = 5
        y[2:4, 6, 1:3] = 4
        q, tracks = f.analyze(y, a)
        self.assertEqual(q["events"], 2)
        self.assertEqual([x["duration"] for x in tracks], [5, 2])
        self.assertEqual(q["frequency"], 2 / 8)
        self.assertEqual(q["area"], 1.5 / 64)
        q, tracks = f.analyze(y, a**2)
        self.assertAlmostEqual(
            tracks[0]["duration"],
            ((a[5] ** 2 + a[6] ** 2) - (a[0] ** 2 + a[1] ** 2)) / 2,
        )

    def test_endpoint_and_mask_censoring(self):
        y, a = sequence()
        y[:] = 1
        y[:3, 1:3, 1:3] = 6
        y[-2:, 4:6, 4:6] = 6
        q, tracks = f.analyze(y, a)
        self.assertEqual((q["events"], q["onsets"], q["complete"]), (2, 1, 0))
        self.assertEqual((q["left_censored"], q["right_censored"]), (1, 1))
        self.assertEqual(q["frequency"], 1 / 8)
        self.assertIsNone(q["duration_s"])
        self.assertEqual([t["duration"] for t in tracks], [2.5, 1.5])
        y, a = sequence()
        y[1, 2, 2] = np.nan
        q, _ = f.analyze(y, a)
        self.assertEqual((q["left_censored"], q["frequency"]), (1, 0))
        self.assertIsNone(q["duration"])

    def test_invalid_arguments(self):
        y, a = sequence()
        for invalid in (
            y[:, :2],
            y - 2,
            np.full_like(y, np.nan),
            np.full_like(y, np.inf),
        ):
            self.assertRaises(ValueError, f.analyze, invalid, a)
        for bad in (a[::-1], a[:-1], a * 0):
            self.assertRaises(ValueError, f.analyze, y, bad)
        self.assertRaises(ValueError, f.analyze, y, a, speed=0)
        self.assertRaises(ValueError, f.analyze, y, a, threshold=np.nan)


class MatchedMeasurement(unittest.TestCase):
    def test_box_exposure(self):
        y = np.array([0.0, 1.0, 0.0])[:, None, None]
        actual = f._shutter(y, np.arange(3.0), 1.0)
        np.testing.assert_allclose(actual[:, 0, 0], [0.125, 0.75, 0.125])
        self.assertRaises(ValueError, f._shutter, y, np.arange(3.0), 1.1)

    def test_synthetic_roundtrip(self):
        y, a = sequence()
        metadata = settings()
        measured = dict(
            metadata,
            source="measurement",
            calibration="synthetic test",
            exposure_s=1 / 16,
        )
        with TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.npz"
            truth = f._shutter(y, a, 0.5)
            truth[:, :, 0] = np.nan
            np.savez(path, luma=10 * truth, angles=a, metadata=json.dumps(measured))
            result = f.compare_measurement(path, y, a, metadata)
            self.assertAlmostEqual(result["min_overlap"], 7 / 8)
            self.assertEqual(result["measured"]["events"], 1)
            for value in result["differences"].values():
                self.assertAlmostEqual(value, 0)
            json.dumps(result, allow_nan=False)
            for key in (
                "yaw_deg",
                "field_deg",
                "diameter_mm",
                "fwhm_arcmin",
                "speed_deg_s",
            ):
                self.assertRaisesRegex(
                    ValueError,
                    key,
                    f.compare_measurement,
                    path,
                    y,
                    a,
                    dict(metadata, **{key: metadata[key] + 1}),
                )
            self.assertRaisesRegex(
                ValueError, "grid", f.compare_measurement, path, y, a + 1, metadata
            )
            self.assertRaisesRegex(
                ValueError,
                "light",
                f.compare_measurement,
                path,
                y,
                a,
                dict(metadata, light="different"),
            )
            self.assertRaisesRegex(
                ValueError,
                "geometry",
                f.compare_measurement,
                path,
                y,
                a,
                dict(metadata, geometry=[1] * 6),
            )
            for invalid in [
                metadata,
                dict(measured, calibration=""),
                dict(measured, exposure_s=0),
            ]:
                np.savez(path, luma=y, angles=a, metadata=json.dumps(invalid))
                self.assertRaises(ValueError, f.load_measurement, path)
            np.savez(path, luma=y, angles=a, metadata=np.array(measured, dtype=object))
            self.assertRaises(ValueError, f.load_measurement, path)


if __name__ == "__main__":
    unittest.main()
