"""Cross-study contracts and controlled camera residuals for the 0.27 suite."""

import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from tools.research.certification import protocol as certification
from tools.research.validation import physical, protocol, view


class Validation(unittest.TestCase):
    def test_same_p008_observations_in_both_protocols(self):
        full = protocol.manifest("work", 2701, None)
        single = certification.manifest("p008", 2701, None)
        self.assertEqual(
            tuple(full["anchors"]["oec-p008"]),
            (
                0.4710314321,
                39.6593328139,
                39.5466008855,
                0.0414110812,
                0.5065280776,
                0.03,
            ),
        )
        self.assertEqual(
            list(certification.poses(full)), list(certification.poses(single))
        )
        for pose in certification.poses(full):
            for confirm in (True, False):
                self.assertEqual(
                    certification.exposures(full, "oec-p008", *pose, confirm),
                    certification.exposures(single, "oec-p008", *pose, confirm),
                )
        plan = protocol.plan(full)
        self.assertEqual(plan["views"], 95)
        self.assertEqual(plan["probes"], 302054400)
        self.assertEqual((plan["arcs"], plan["paths"]), (50818, 21696995328))
        self.assertLess(
            protocol.plan(protocol.manifest("pilot", 2701, None))["paths"],
            plan["paths"],
        )
        with self.assertRaises(ValueError):
            protocol.manifest("camera", 2701, None)

    def test_examples_and_offline_document(self):
        d = view.current(sample="smoke")
        self.assertEqual(d["status"], "complete")
        self.assertEqual({r["source"] for r in d["comparisons"]}, {"simulation pair"})
        self.assertEqual(d["counts"]["arcs"], 440)
        for k in ("adaptive", "tolerance", "temporal", "angles", "comparisons"):
            self.assertTrue(d[k])
        d["test"] = "</script>"
        doc = view.document(d)
        for token in (
            "__JS__",
            "__CSS__",
            "__LOCAL__",
            "__DATA__",
            '"test":"</script>',
        ):
            self.assertNotIn(token, doc)
        self.assertIn(r"\u003c/script>", doc)
        with self.assertRaises(ValueError):
            view.current(sample="../bogus")

    def test_bundled_p008(self):
        d = view.current(sample="p008")
        self.assertEqual(d["status"], "complete")
        m = d["protocol"]
        self.assertEqual(
            (m["version"], m["master"], m["profile"]), ("0.27.0", 2701, "p008")
        )
        self.assertEqual(tuple(m["anchors"]["oec-p008"]), certification.P008)
        self.assertEqual(len(d["angles"]), 95)
        self.assertEqual(
            {(r["split"], r["yaw"], r["tilt"]) for r in d["angles"]},
            set(certification.poses(m)),
        )
        self.assertEqual(sum(r["views"] for r in d["checks"]), 95)
        self.assertEqual(
            sum(r["density"] ** 2 for r in d["probes"]), d["counts"]["probes"]
        )
        self.assertEqual(len(d["probes"]), d["counts"]["grids"])
        for yaw in (10, 35):
            points = {
                r["density"]: r["return"]
                for r in d["probes"]
                if r["yaw"] == yaw and r["tilt"] == 2 and r["dx"] == r["dy"] == 0.5
            }
            self.assertLess(points[192], 0.68)
            self.assertGreater(points[384], 0.68)
            self.assertAlmostEqual(points[768], 0.68064818346, places=10)
            self.assertLess(abs(points[768] - points[384]), points[768] - 0.68)
        self.assertNotIn("__JS__", view.document(d))

    def test_shutter_moments(self):
        for n in range(6):
            expected = 0.0 if n % 2 else 1 / (2**n * (n + 1))
            self.assertAlmostEqual(sum(w * x**n for x, w in physical.SHUTTER), expected)

    def test_shared_gain_preserves_motion(self):
        y = np.ones((4, 12, 12))
        y[1, 3:6, 2:4] = 8.0
        a = np.arange(4.0) + 0.25

        def residual(p):
            return physical.compare(y, p, a, 8.0, 0.9, [1.5, 2.0, 3.0], {})

        rows, frames = residual(y * 4.0)
        self.assertEqual(len(frames), 4)
        for r in rows:
            self.assertAlmostEqual(r["scale"], 0.25)
            self.assertAlmostEqual(r["rmse"], 0)
            self.assertAlmostEqual(r["curve_rmse"], 0)
        changed = y.copy()
        changed[1] *= 2
        self.assertGreater(residual(changed)[0][0]["curve_rmse"], 0.1)
        changed[2, :3] = np.nan
        with self.assertRaisesRegex(ValueError, "Silhouette"):
            residual(changed)

    def test_external_npz_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            info = dict(
                source="measurement",
                calibration="fixture only",
                cut="old-european",
                material="diamond",
                light="studio",
                geometry=list(certification.P008),
                field_deg=30.0,
                yaw_deg=25.0,
                fwhm_arcmin=60.0,
                diameter_mm=6.5,
                speed_deg_s=8.0,
                exposure_s=0.002,
            )

            def write(**delta):
                np.savez(
                    folder / "fixture.npz",
                    luma=np.ones((3, 12, 12)),
                    angles=[0.125, 0.25, 0.375],
                    metadata=json.dumps({**info, **delta}),
                )
                return physical.inventory(folder)

            entries = write()
            self.assertNotIn("fixture", json.dumps(entries))
            self.assertEqual(
                protocol.plan(protocol.manifest("camera", 2701, None, entries))["arcs"],
                18,
            )
            for kwargs in (
                dict(source="simulation"),
                dict(exposure_s=0.012),
                dict(geometry=[0.5, 40, 40, 0.12, 0.9, 0.03]),
                dict(diameter_mm=101),
            ):
                with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                    write(**kwargs)
