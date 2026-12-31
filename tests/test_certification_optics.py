"""Crossed fire validation and physical detector sampling."""

import json
import math
import os
import unittest
from pathlib import Path

import numpy as np

from tools.research.certification import optics as o
from tools.research.estimators import Arc
from tools.research.firelab.capture import launch, reduce_record
from tools.research.firelab.protocol import encode
from tools.research.refine_analysis import rebin

BIN = Path(os.getenv("GEMTRACE_BINARY", "build/gemtrace")).resolve()


def spec(profile="smoke"):
    return dict(master=2601, field=30.0, blur=60.0, optics=o.settings(profile))


class FilmStore:
    """Small in-memory three-view film with reproducible nonuniform XYZ."""

    def __init__(self):
        self.manifest = spec()
        self.paths = 0
        self.arcs = 0

    @staticmethod
    def key(x):
        return encode(x)

    def batch(self, jobs):
        for x in jobs:
            width = x["width"]
            self.arcs += 1
            self.paths += 6 * width**2 * x["spp"]
            labels = np.array(
                [(j, pixel, 0) for j in range(3) for pixel in range(width**2)]
            )
            arc = Arc(labels, width)
            xyz = np.random.default_rng(x["seed"]).uniform(0.02, 0.3, (len(labels), 6))
            if x["detector-fwhm"]:
                xyz = (xyz + np.roll(xyz, 1, axis=0)) / 2
            yield dict(arc=arc, mask=width, metrics=arc.evaluate(xyz)[0], xyz=xyz)


class OpticalDesign(unittest.TestCase):
    def test_frozen_cost_and_streams(self):
        m = spec("work")
        s = m["optics"]
        self.assertEqual(len(list(o.cells(s))), 9)
        self.assertEqual(sum(z["paths"] for z in o.plan(m)), 14691041280)
        self.assertEqual(sum(z["arcs"] for z in o.plan(m)), 1800)
        self.assertEqual(s["fire"], [64, 128, 256, 512, 1024, 8192])
        keys = set()
        for name, light, split in o.cells(s):
            self.assertEqual(
                split == "holdout",
                name == "oec-5375" or light == "soft-window",
            )
            for n in s["fire"]:
                for trial in range(s["trials"]):
                    for r, jobs in o.fire_jobs(m, name, light, n, trial).items():
                        self.assertEqual(sum(x["spp"] for x in jobs), n * (r or 1))
                        for x in jobs:
                            self.assertEqual(x["spp"] % 8, 0)
                            self.assertEqual(x["packet-size"], 8)
                            for k in ("seed", "wavelength-seed"):
                                self.assertNotIn(x[k], keys)
                                keys.add(x[k])
            for factor in s["factors"]:
                jobs = [
                    o.detector_job(m, name, light, factor, 0, b) for b in o.blurs(m)
                ]
                self.assertEqual(jobs[0], dict(jobs[1], **{"detector-fwhm": 0.0}))
                row = jobs[0]
                self.assertEqual(row["width"] ** 2 * row["spp"], 24**2 * 1024)
                self.assertGreaterEqual(row["spp"], 8)
        with self.assertRaises(ValueError):
            o.plan(dict(m, field=5, blur=300))

    def test_forecasts_and_holdout(self):
        v = dict(pool=0.5, sym_1=0.4, cancel_1=0.45, cancel_half=0.38)
        q = o.estimates(v, 2)
        self.assertAlmostEqual(q["finite_half"], 0.5 - 0.1 / math.sqrt(2))
        self.assertAlmostEqual(q["finite_cancel"], 0.5 - 0.05 / math.sqrt(2))
        self.assertAlmostEqual(q["finite_one"], 0.45)
        rows = [
            dict(spp=64, ratio=8, split=split, method=method, error=error)
            for i, method in enumerate(o.METHODS)
            for split, error in [("calibration", abs(i - 2)), ("holdout", i * 1e6)]
        ]
        self.assertEqual(o.fit(rows), {(64, 8): o.METHODS[2]})
        rows.reverse()
        self.assertEqual(o.fit(rows), {(64, 8): o.METHODS[2]})

    def test_reduction_and_corruption(self):
        db = FilmStore()
        batch = db.batch
        db.batch = lambda xs: list(batch(xs))
        t = {k: [] for k in o.TABLES}
        o.run(db, t, lambda: None)
        self.assertEqual(db.paths, sum(r["paths"] for r in o.plan(db.manifest)))
        self.assertEqual(db.arcs, sum(r["arcs"] for r in o.plan(db.manifest)))
        self.assertEqual(
            set(row["split"] for row in t["fire"]), {"calibration", "holdout"}
        )
        for row in t["detector"]:
            if row["factor"] == 2 and row["detector"] == "fixed":
                self.assertEqual(
                    (row["bias"], row["rmse"], row["blur_bias"]), (0, 0, 0)
                )
            if not row["fwhm"]:
                self.assertEqual(row["blur_delta"], 0)
        t = json.loads(encode(t))
        o.validate(db.manifest, t)
        locked = next(
            r
            for r in t["forecasts"]
            if r["method"] == "locked" and r["split"] == "holdout"
        )
        prior = locked["choice"]
        locked["choice"] = "invalid"
        with self.assertRaisesRegex(ValueError, "calibration"):
            o.validate(db.manifest, t)
        locked["choice"] = prior
        t["fields"][0]["spp"] += 8
        with self.assertRaisesRegex(ValueError, "budget"):
            o.validate(db.manifest, t)


@unittest.skipUnless(BIN.is_file(), "Build the CPU executable first")
class DetectorNative(unittest.TestCase):
    def test_blur_then_integrate(self):
        m = spec()

        def capture(factor, b):
            x = o.detector_job(m, "oec-5375", "studio", factor, 0, b)
            return reduce_record(launch(BIN, x))

        target = capture(1, 60)
        fine = capture(2, 60)
        clear = capture(2, 0)
        self.assertEqual(fine["paths"], target["paths"])
        self.assertEqual(fine["mask"], clear["mask"])

        def integrate(record):
            return rebin(record["arc"], record["xyz"], 24, target["arc"], 12)

        self.assertFalse(np.allclose(integrate(fine), integrate(clear)))
        self.assertEqual(integrate(fine).shape, target["xyz"].shape)
        self.assertTrue(np.isfinite(integrate(fine)).all())


if __name__ == "__main__":
    unittest.main()
