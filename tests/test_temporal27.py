"""Reproducible sampling, finite shutter and registered rocking controls."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from tools.research.engine import digest
from tools.research.firelab.protocol import encode
from tools.research.scintillation.flashes import _shutter, analyze
from tools.research.validation import temporal as tr
from tools.research.validation.protocol import ANCHORS


def manifest(profile):
    return dict(
        master=2701,
        field=30.0,
        blur=60.0,
        anchors=ANCHORS,
        temporal=tr.settings(profile),
    )


class Acquisition(unittest.TestCase):
    def test_work_plan_and_phase_registration(self):
        m = manifest("work")
        cfg = m["temporal"]
        angles = set(tr.lattice(cfg))
        self.assertEqual(len(angles), 1040)
        self.assertEqual(sum(r["arcs"] for r in tr.plan(m)), 33280)
        self.assertEqual(sum(r["paths"] for r in tr.plan(m)), 12779520000)
        self.assertEqual(cfg["steps"][:3], [0.03125, 0.0625, 0.125])
        for step in cfg["steps"]:
            zero, shifted = (tr.centers(cfg, step, phase) for phase in cfg["phases"])
            self.assertEqual(zero, cfg["angles"][:: round(step / cfg["steps"][0])])
            self.assertEqual(shifted, [a + 0.5 * step for a in zero])
            self.assertEqual(shifted[-1] - shifted[0], 16)
            self.assertTrue(set(shifted) <= angles)
            self.assertTrue(set(zero).isdisjoint(shifted))
            for extra in tr._support(shifted, cfg["steps"][0]):
                self.assertTrue(set(extra) <= angles)

    def test_pairing_by_repeat_and_light(self):
        m = manifest("work")
        cfg = m["temporal"]
        streams = set()
        for light in cfg["lights"]:
            for repeat in range(cfg["repeats"]):
                pairs = set()
                for name in cfg["names"]:
                    for spp in cfg["budgets"]:
                        for angle in (0.125, 0.140625, 2.5, 20.125):
                            x = tr.request(m, name, light, spp, repeat, angle)
                            self.assertEqual((x["tilt"], x["spp"]), (angle, spp))
                            self.assertEqual(x["lower-half"], ANCHORS[name][4])
                            pairs.add((x["seed"], x["wavelength-seed"]))
                self.assertEqual(len(pairs), 1)
                streams.update(pairs)
        self.assertEqual(len(streams), 4)

    def test_exposure_uses_fine_knots_before_decimation(self):
        cfg = tr.settings("work")
        fine = cfg["steps"][0]
        angles = tr.lattice(cfg)
        index = {a: j for j, a in enumerate(angles)}
        y = np.random.default_rng(2701).random((len(angles), 4, 4))
        seq = cfg["angles"]
        raw = y[[index[a] for a in seq]]
        full = _shutter(raw, np.array(seq), fine)
        np.testing.assert_allclose(tr.expose(y, index, seq, fine, fine), full)
        for step in cfg["steps"]:
            observed = tr.expose(y, index, tr.centers(cfg, step, 0), fine, fine)
            np.testing.assert_allclose(observed, full[:: round(step / fine)])
        self.assertRaises(ValueError, tr.expose, y, index, seq, fine, 2 * fine)

    def test_phase_can_hide_an_identical_flash(self):
        cfg = tr.settings("work")
        observed = []
        for phase in cfg["phases"]:
            a = np.array(tr.centers(cfg, 1.0, phase))
            y = np.ones((len(a), 8, 8))
            pulse = abs(a - 4.625) < 0.25
            y[pulse, 3:5, 3:5] = 7
            result, _ = analyze(y, a, cfg["threshold"], cfg["speed"])
            observed.append(result["onsets"])
        self.assertEqual(observed, [0, 1])

    def test_coupling_control(self):
        def constant(y):
            return [(np.ones(1), np.array([y]))] * 5

        r = tr.controls(constant(2), constant(3))
        self.assertEqual(
            (r["motion"], r["shared_stationary"], r["variation"]), (0, 0, 0)
        )
        self.assertAlmostEqual(r["independent_motion"], 0.2)
        self.assertEqual(r["independent_motion"], r["stationary"])


class _Arc:
    def __init__(self):
        self.labels = np.column_stack((np.zeros(144, dtype=int), np.arange(144)))
        self.panes = {2: (np.arange(144),)}

    def facets(self, j, xyz):
        return np.array([144]), np.array([float(xyz[:, 1].mean())])


class _MemoryStore:
    """Deterministic records with one pulse and no geometry noise."""

    def __init__(self, root):
        self.root = Path(root)
        self.manifest = manifest("smoke")
        self.verify = False

    def key(self, x):
        return digest(encode(x).encode())

    def batch(self, jobs):
        for x in jobs:
            xyz = np.ones((144, 6))
            if 6 <= x["tilt"] < 10:
                xyz[64:67, 1] = 8.0
            yield dict(
                panes={2: dict(yaw=x["yaw"], elevation=90 - x["tilt"], brightness=1.0)},
                arc=_Arc(),
                xyz=xyz,
            )


class TemporalReplay(unittest.TestCase):
    def test_film_replay_and_tampering(self):
        with TemporaryDirectory() as root:
            db = _MemoryStore(root)

            def generate():
                tables = {k: [] for k in tr.TABLES}
                tr.run(db, tables, lambda: None)
                tr.validate(db.manifest, tables)
                return tables

            t = generate()
            self.assertEqual(len(t["temporal_frames"]), 160)
            self.assertEqual(len(t["films"]), 8)
            self.assertEqual(len(t["temporal_samples"]), 96)
            self.assertEqual(len(t["temporal"]), 24)
            db.verify = True
            self.assertEqual(generate(), t)
            row = t["films"][0]
            film, angles, meta = tr.load_film(db.root, row)
            self.assertEqual(film.shape, (9, 12, 12))
            self.assertEqual(angles.tolist(), db.manifest["temporal"]["angles"])
            self.assertEqual(meta["source"], "simulation")
            self.assertEqual(meta["exposure_s"], 0)
            self.assertRaises(
                ValueError, tr.load_film, root, dict(row, file="../bad.npz")
            )
            path = db.root / "films" / row["file"]
            path.write_bytes(path.read_bytes() + b"edited")
            self.assertRaises(ValueError, tr.load_film, root, row)
            t["temporal_samples"].pop()
            self.assertRaises(ValueError, tr.validate, db.manifest, t)
