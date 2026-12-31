"""Detector acquisition, nonlinear reduction, uncertainty and replay contracts."""

import math
from types import SimpleNamespace
import unittest

import numpy as np

from tools.research.engine import digest
from tools.research.firelab.protocol import encode
from tools.research.focus import detector as d
from tools.research.validation.protocol import ANCHORS


def manifest(profile="smoke"):
    steep = list(ANCHORS["oec-5375"])
    steep[2] = 39.573725662
    return dict(
        master=2801,
        anchors={**ANCHORS, "oec-steep": steep},
        field=30.0,
        blur=60.0,
        detector=d.settings(profile),
    )


class Acquisition(unittest.TestCase):
    def test_equal_budget_and_fixed_window(self):
        for profile, arcs, paths in [
            ("smoke", 80, 1658880),
            ("pilot", 792, 65691648),
            ("work", 32832, 7564492800),
        ]:
            m = manifest(profile)
            cfg = m["detector"]
            plan = d.plan(m)
            self.assertEqual(sum(r["arcs"] for r in plan), arcs)
            self.assertEqual(sum(r["paths"] for r in plan), paths)
            self.assertEqual(len({r["paths"] for r in plan}), 1)
            for step in cfg["steps"]:
                seq = cfg["angles"][:: round(step / cfg["steps"][0])]
                self.assertEqual((seq[0], seq[-1]), (8.125, 16.125))
                self.assertEqual(len(seq), round(8 / step) + 1)
            cfg["channels"]["left"][1] = 32
            with self.assertRaises(ValueError):
                d.plan(m)

    def test_pairing_only_across_cuts_and_angles(self):
        m = manifest("work")
        cfg = m["detector"]
        streams = set()
        for channel, (side, spp) in cfg["channels"].items():
            for light in cfg["lights"]:
                for repeat in range(cfg["repeats"]):
                    bank = set()
                    for name in cfg["names"]:
                        for angle in (8.125, 11.46875, 16.125):
                            x = d.request(m, name, light, repeat, channel, angle)
                            self.assertEqual((x["width"], x["spp"]), (side, spp))
                            self.assertEqual(
                                (x["fov"], x["detector-fwhm"]), (30.0, 60.0)
                            )
                            self.assertEqual(x["pavilion"], m["anchors"][name][2])
                            bank.add((x["seed"], x["wavelength-seed"]))
                    self.assertEqual(len(bank), 1)
                    self.assertTrue(streams.isdisjoint(bank))
                    streams.update(bank)
        self.assertEqual(len(streams), 32)

    def test_shutter_with_overlapping_exposures(self):
        step = 1 / 64
        # Integrate a triangular pulse at the finest physical shutter.
        y = np.array([0.0, 0.0, 1.0, 0.0, 0.0])
        expected = np.array([0.0, 0.25, 0.5, 0.25, 0.0])
        np.testing.assert_allclose(d.expose(y, step, 2 * step), expected)
        y = np.array([1.0, 0.0, 0.0])
        np.testing.assert_allclose(d.expose(y, step, step), [0.875, 0.125, 0])
        with self.assertRaises(ValueError):
            d.expose(y, step, 2.1 * step)


def inputs(cfg):
    return {
        k: np.ones((len(cfg["angles"]), side, side))
        for k, (side, _) in cfg["channels"].items()
    }


class DetectorReduction(unittest.TestCase):
    def test_support_integration_and_saturation(self):
        cfg = d.settings("smoke")
        raw = inputs(cfg)
        raw["fine"][:, 0, 0] = np.nan
        raw["fine"][:, 5, 7] = 9.0
        raw["native"][:, 2, 3] = 10.0
        out = d.films(cfg, raw)
        for movie in out.values():
            self.assertTrue(np.isnan(movie[:, 0, 0]).all())
        np.testing.assert_allclose(out["binned"][:, 2, 3], 3.0)
        # One subpixel saturates even though its unsaturated 2x2 mean is below 4.
        np.testing.assert_allclose(out["fine_saturated"][:, 2, 3], 1.75)
        np.testing.assert_allclose(out["native"][:, 2, 3], 10.0)
        np.testing.assert_allclose(out["saturated"][:, 2, 3], 4.0)
        rows = {r["method"]: r for r in d._measure(cfg, out, 2.0)}
        self.assertEqual(rows["native"]["clipped"], 0.0)
        self.assertAlmostEqual(rows["saturated"]["clipped"], 1 / 143)
        self.assertAlmostEqual(rows["fine_saturated"]["clipped"], 1 / 143)
        self.assertLess(rows["saturated"]["brightness"], rows["native"]["brightness"])
        raw["left"][:, 4, 4] = np.nan
        with self.assertRaises(ValueError):
            d.films(cfg, raw)

    def test_average_signals_before_or_after_tracking(self):
        cfg = d.settings("smoke")
        raw = inputs(cfg)
        # Each separate camera sees a disconnected pair of adjacent bright pixels.
        # Pooling halves the peaks below threshold, while preserving mean brightness.
        raw["left"][2, 2, 1:3] = 2.8
        raw["right"][2, 7, 7:9] = 2.8
        films = d.films(cfg, raw)
        rows = {r["method"]: r for r in d._measure(cfg, films, 2.0)}
        self.assertAlmostEqual(rows["score"]["brightness"], rows["array"]["brightness"])
        self.assertEqual(rows["score"]["rate_hz"], 1.0)
        self.assertEqual(rows["score"]["load"], 0.25)
        self.assertEqual(rows["score"]["duration_ms"], 250.0)
        self.assertEqual(rows["array"]["rate_hz"], 0.0)
        self.assertEqual(rows["array"]["load"], 0.0)
        self.assertIsNone(rows["array"]["duration_ms"])


class MemoryStore:
    """Two independent blocks differing by +1 in linear Y and by one track."""

    def __init__(self):
        self.manifest = manifest()
        cfg = self.manifest["detector"]
        self.second = {
            d.request(self.manifest, cfg["names"][0], "studio", 1, k, 8.125)["seed"]
            for k in cfg["channels"]
        }

    def key(self, x):
        return digest(encode(x).encode())

    def batch(self, jobs):
        for x in jobs:
            count = x["width"] ** 2
            ids = np.arange(count, dtype=int)
            arc = SimpleNamespace(
                labels=np.column_stack((np.zeros_like(ids), ids)), panes={2: (ids,)}
            )
            second = x["seed"] in self.second
            xyz = np.ones((count, 6)) * (2.0 if second else 1.0)
            if second and x["tilt"] == 10.125:
                xyz[14:16, 1] = 8.0
            pane = dict(
                yaw=x["yaw"],
                elevation=90 - x["tilt"],
                brightness=float(xyz[:, 1].mean()),
            )
            yield dict(panes={2: pane}, arc=arc, xyz=xyz)


class DetectorReplay(unittest.TestCase):
    def test_tables_uncertainty_and_corruption(self):
        db = MemoryStore()
        t = {k: [] for k in d.TABLES}
        d.run(db, t, lambda: None)
        d.validate(db.manifest, t)
        self.assertEqual(len(t["detector_frames"]), 80)
        self.assertEqual(len(t["detector_samples"]), 48)
        self.assertEqual(len(t["detector"]), 24)
        self.assertEqual(len(t["detector_pairs"]), 28)
        first = t["detector"][0]
        self.assertEqual(first["method"], "native")
        self.assertEqual(first["rate_refine"], 0.5)
        self.assertEqual(first["rate_refine_se"], 0.5)
        self.assertEqual(first["load_refine"], 0.125)
        self.assertEqual(first["load_refine_se"], 0.125)
        self.assertGreater(first["pixel_sd"], math.sqrt(0.5))
        last = t["detector"][-1]
        self.assertIsNone(last["rate_refine"])
        self.assertIsNone(last["rate_refine_se"])
        delta = next(r for r in t["detector_pairs"] if r["reference"] == "score")
        self.assertEqual(delta["rate_delta"], 0.0)
        self.assertAlmostEqual(delta["brightness_delta"], 0.0)
        delta["rate_delta"] += 1
        with self.assertRaises(ValueError):
            d.validate(db.manifest, t)
        delta["rate_delta"] -= 1
        t["detector_frames"][0]["key"] = t["detector_frames"][1]["key"]
        with self.assertRaises(ValueError):
            d.validate(db.manifest, t)
