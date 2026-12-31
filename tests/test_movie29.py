"""Paired movie invariants and deterministic examples."""

from types import SimpleNamespace
from unittest import TestCase
import numpy as np

from tools.research.engine import digest
from tools.research.firelab.protocol import encode
from tools.research.paired import movie
from tools.research.paired.protocol import ANCHORS
from tools.research.scintillation.flashes import calibrate, analyze


def manifest(profile="smoke"):
    return dict(
        anchors=ANCHORS,
        field=30.0,
        blur=60.0,
        master=2901,
        movie=movie.settings(profile),
    )


class Acquisition(TestCase):
    def test_nested_arcs_equal_path_cost(self):
        for p, n, b in (
            ("smoke", 168, 4644864),
            ("pilot", 2196, 168652800),
            ("overnight", 69264, 13617856512),
        ):
            m = manifest(p)
            cfg = m["movie"]
            self.assertEqual(sum(r["arcs"] for r in movie.plan(m)), n)
            self.assertEqual(sum(r["paths"] for r in movie.plan(m)), b)
            self.assertEqual(len({r["paths"] for r in movie.plan(m)}), 1)
            for domain, start in (("inside", 0.25), ("stress", 8.625)):
                for step in cfg["steps"]:
                    a = cfg["angles"][domain][:: round(step / cfg["steps"][0])]
                    self.assertEqual((a[0], a[-1]), (start, start + 7.5))
                    self.assertEqual(a[1] - a[0], step)
            cfg["channels"]["binned"][1] = 16
            with self.assertRaises(ValueError):
                movie.plan(m)

    def test_transport_seeds_and_frozen_cuts(self):
        m = manifest("overnight")
        streams = {}
        for domain, angles in m["movie"]["angles"].items():
            for angle in (angles[0], angles[-1]):
                for name, g in ANCHORS.items():
                    for method in m["movie"]["methods"]:
                        x = movie.request(m, name, domain, "studio", 0, method, angle)
                        self.assertEqual(
                            x["roulette"],
                            "standard" if method == "standard" else "keep-tir",
                        )
                        self.assertEqual(x["pavilion"], g[2])
                        stream = (domain, method == "binned")
                        seeds = (x["seed"], x["wavelength-seed"])
                        self.assertEqual(streams.setdefault(stream, seeds), seeds)
        self.assertEqual(len(set(streams.values())), 4)


class Thresholds(TestCase):
    def test_dense_calibration_matches_default_and_decimation_preserves_signal(self):
        y = np.ones((5, 2, 2))
        y[2, 0, :] = 2.5
        a = np.arange(5)
        cal = calibrate(y, a)
        self.assertEqual(analyze(y, a), analyze(y, a, calibration=cal))
        fixed, _ = analyze(y[::2], a[::2], calibration=cal)
        adaptive, _ = analyze(y[::2], a[::2])
        self.assertEqual(fixed["mean_luminance"], adaptive["mean_luminance"])
        self.assertEqual((fixed["onsets"], adaptive["onsets"]), (1, 0))
        with self.assertRaises(ValueError):
            analyze(y, a, calibration=(1.0, np.ones((3, 3))))
        with self.assertRaises(ValueError):
            analyze(y, a, calibration=(1.0, np.full((2, 2), np.nan)))

    def test_fine_area_and_support(self):
        cfg = movie.settings("smoke")
        raw = {k: np.ones((7, n, n)) for k, (n, spp) in cfg["channels"].items()}
        raw["binned"][:, 0, 1] = np.nan
        raw["binned"][:, 2, 3] = 9.0
        movies = movie.films(cfg, raw)
        for y in movies.values():
            self.assertTrue(np.isnan(y[:, 0, 0]).all())
        np.testing.assert_allclose(movies["binned"][:, 1, 1], 3.0)
        np.testing.assert_allclose(movies["keep-tir"][:, 1, 1], 1.0)


class MovieSource:
    """One mid-arc flash on Steep only, in one of two blocks."""

    def __init__(self):
        self.manifest = manifest()
        self.first = movie.request(
            self.manifest, "oec-steep", "inside", "studio", 0, "standard", 0.25
        )["seed"]

    def key(self, x):
        return digest(encode(x).encode())

    def batch(self, jobs):
        for x in jobs:
            ids = np.arange(x["width"] ** 2)
            arc = SimpleNamespace(labels=np.column_stack([ids, ids]), panes={2: (ids,)})
            xyz = np.ones((len(ids), 6))
            if (
                x["seed"] == self.first
                and x["pavilion"] == ANCHORS["oec-steep"][2]
                and x["tilt"] == 4
            ):
                xyz[1:3, 1] = 4
            pane = dict(
                yaw=x["yaw"],
                elevation=90 - x["tilt"],
                brightness=float(xyz[:, 1].mean()),
            )
            yield dict(arc=arc, xyz=xyz, panes={2: pane}, transport={"surface_hits": 1})


class Reduction(TestCase):
    def test_paired_movie_errors_and_replay(self):
        db = MovieSource()
        t = {k: [] for k in movie.TABLES}
        movie.run(db, t, lambda: None)
        movie.validate(db.manifest, t)
        self.assertEqual(len(t["movie_frames"]), 168)
        self.assertEqual(len(t["movie_samples"]), 144)
        x = t["movie"][0]
        self.assertAlmostEqual(x["load"], 1 / 12)
        self.assertAlmostEqual(x["load_refine"], 1 / 12)
        self.assertAlmostEqual(x["load_refine_se"], 1 / 12)
        self.assertEqual(x["duration_ms_n"], 1)
        self.assertIsNone(x["duration_ms_se"])
        p = t["movie_pairs"][0]
        self.assertAlmostEqual(p["load_delta"], 1 / 12)
        self.assertAlmostEqual(p["load_se"], 1 / 12)
        self.assertIsNone(p["duration_ms_delta"])
        self.assertEqual(p["duration_ms_n"], 0)
        for table, key in (
            ("movie_frames", "seed"),
            ("movie_samples", "load"),
            ("movie_pairs", "rate_hz_delta"),
            ("movie", "load_refine"),
        ):
            row = t[table][0]
            old = row[key]
            row[key] += 1
            with self.assertRaises(ValueError):
                movie.validate(db.manifest, t)
            row[key] = old
