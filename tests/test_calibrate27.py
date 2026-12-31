"""Synthetic camera preparation fixtures. No laboratory measurements."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from tools.research.validation import calibrate as prep, physical


class CameraPreparation(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.raw = self.root / "raw.npz"
        self.meta = self.root / "settings.json"
        self.out = self.root / "recordings" / "clip.npz"
        self.info = dict(
            source="measurement",
            calibration="synthetic test only",
            linear_luminance=True,
            saturation_dn=1023,
            cut="old-european",
            material="diamond",
            light="studio",
            field_deg=30,
            yaw_deg=25,
            diameter_mm=6.5,
            fwhm_arcmin=60,
            exposure_s=0.005,
            speed_deg_s=8,
            geometry=dict(zip(prep.GEOMETRY, [0.48, 40, 39.5, 0.04, 0.5375, 0.03])),
        )
        self.meta.write_text(json.dumps(self.info))
        response = np.ones((12, 12), dtype=np.uint16)
        response[:, 6:] *= 2
        base = np.array([50, 60, 110], dtype=np.uint16)[:, None, None]
        self.arrays = dict(
            raw=base * response + 20,
            mask=np.ones((3, 12, 12), dtype=bool),
            dark=np.full((12, 12), 20, dtype=np.uint16),
            flat=np.stack([80 * response + 20, 120 * response + 20]),
            angles=np.array([1, 1.125, 1.25]),
        )
        np.savez(self.raw, **self.arrays)

    def test_template_and_cli(self):
        blank = self.root / "blank.json"
        with redirect_stdout(StringIO()) as fp:
            prep.cli(["template", str(blank)])
            self.assertEqual(json.loads(blank.read_text()), prep.template())
            with self.assertRaises(FileExistsError):
                prep.cli(["template", str(blank)])
            with self.assertRaises(ValueError):
                prep.convert(self.raw, blank, self.out)
            prep.cli(["convert", str(self.raw), str(self.meta), str(self.out)])
            prep.cli(["check", str(self.out)])
        self.assertNotIn(self.info["calibration"], fp.getvalue())
        record, y, a = physical.inspect(self.out)
        self.assertEqual(physical.inventory(self.out.parent), [record])
        self.assertEqual(record["geometry"][4], 0.5375)
        self.assertEqual(y.shape, (3, 12, 12))
        np.testing.assert_array_equal(a, self.arrays["angles"])
        np.testing.assert_allclose(y.mean(axis=(1, 2)), [75, 90, 165])
        np.testing.assert_allclose(y[:, 1, 0], y[:, 1, 11])
        original = self.out.read_bytes()
        with self.assertRaises(ValueError):
            prep.convert(self.raw, self.meta, self.out)
        self.assertEqual(self.out.read_bytes(), original)

    def test_mask_and_floor_before_unsigned_subtraction(self):
        z = self.arrays
        z["mask"] = z["mask"][0]
        z["mask"][0, 0] = False
        z["flat"][:, 0, 0] = 1023
        z["raw"][:, 0, 0] = 1023
        z["raw"][1, 5, 5] = 2
        y, report = prep.correct(z, 1023)
        self.assertEqual(report["clamped"], 1)
        self.assertEqual(report["visible"], 3 * (144 - 1))
        self.assertEqual(y[1, 5, 5], 0)
        self.assertTrue(np.isnan(y[:, 0, 0]).all())

    def test_saturation_before_averaging(self):
        for key in ("raw", "dark", "flat"):
            with self.subTest(key=key):
                z = {k: v.copy() for k, v in self.arrays.items()}
                z[key].flat[0] = 1023
                with self.assertRaisesRegex(ValueError, "Saturated"):
                    prep.correct(z, 1023)

    def test_invalid_mask_calibration_or_provenance(self):
        for k, value in [
            ("mask", np.zeros((12, 12), dtype=bool)),
            ("mask", np.full((12, 12), 255)),
            ("dark", np.zeros((11, 12))),
            ("flat", np.full((12, 12), 20)),
            ("raw", np.full((3, 12, 12), np.nan)),
        ]:
            with self.subTest(field=k), self.assertRaises(ValueError):
                prep.correct({**self.arrays, k: value}, 1023)
        for k, value in [
            ("source", "simulation"),
            ("linear_luminance", False),
            ("saturation_dn", 0),
            ("calibration", ""),
            ("geometry", dict(self.info["geometry"], table_fraction=48)),
        ]:
            with self.subTest(field=k), self.assertRaises(ValueError):
                prep.metadata({**self.info, k: value})

    def test_failed_verification_never_publishes(self):
        for angles in ([1, 1.125, 1], [1, 1.01, 1.02], [0, 1, 2], [1, 2]):
            with self.subTest(angles=angles):
                np.savez(self.raw, **dict(self.arrays, angles=angles))
                with self.assertRaises(ValueError):
                    prep.convert(self.raw, self.meta, self.out)
                self.assertFalse(self.out.exists())
                self.assertFalse(list(self.out.parent.glob("*.npz")))


if __name__ == "__main__":
    unittest.main()
