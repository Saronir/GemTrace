"""Numerical identities, native sampling, viewer and persistence checks."""

import json
import math
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from tools.research.design import DOMAINS, search
from tools.research.estimators import Arc
from tools.research.firelab import capture, view
from tools.research.firelab import optical as op
from tools.research.firelab import protocol as p

BIN = Path(os.environ.get("GEMTRACE_BINARY", "build/gemtrace")).resolve()


def make_flags(**kw):
    return p.scene_flags("oec", p.CONTROLS["oec"], "studio", 12, 32, (101, 1), **kw)


class Protocol(unittest.TestCase):
    def test_paths(self):
        for name, s in p.PROFILES.items():
            spec = p.manifest(name, 2301, 1, p.specimens(), None)
            self.assertEqual(len(spec["methods"]), 16)
            self.assertLessEqual(s.native[-1], s.chunk * s.chunks)
            for level in s.native:
                self.assertIn(
                    level, [s.chunk * 2**i for i in range(s.chunks.bit_length())]
                )
            if name == "night":
                self.assertEqual(s.native[-1], 262144)
            for n in s.levels:
                if n >= 32:
                    for _, _, k, _, _ in p.methods():
                        self.assertEqual(n % k, 0)
            self.assertGreater(p.plan(spec)["paths"], 0)
        self.assertEqual(p.plan(spec)["paths"], 25011044352)
        self.assertEqual(len(spec["variants"]), 13)
        self.assertEqual(
            (DOMAINS["oec"][4], DOMAINS["round"][4]), ((0.4, 0.6), (0.75, 0.85))
        )
        self.assertEqual(p.PROFILES["night"].lengths[-1], 0.85)
        with self.assertRaises(ValueError):
            p.manifest("night", 0, 1, p.specimens(), None)

    def test_finalists(self):
        with TemporaryDirectory() as name:
            f = Path(name) / "lock-specimens.json"
            f.write_text(p.encode(p.CONTROLS))
            a = p.specimens(f)
            self.assertEqual(
                p.plan(p.manifest("night", 11, 1, a, None))["paths"], 48663134208
            )
            self.assertEqual(a["control"], a["finalist"])
            f.write_text('{"round":[1],"oec":[]}')
            with self.assertRaises(ValueError):
                p.specimens(f)

    def test_streams(self):
        ref = make_flags()
        for k, v in p.variants("night"):
            other = make_flags(panel=v)
            for i in ("seed", "wavelength-seed"):
                self.assertEqual(ref[i], other[i])
        self.assertNotEqual(ref["seed"], ref["wavelength-seed"])
        self.assertNotEqual(p.seed("depth", 0), p.seed("test", 0))
        self.assertNotEqual(p.seed("confirmation", 1), p.seed("training", 1))

    def test_balanced_starts(self):
        def evaluate(batch):
            return [
                {
                    "failures": 0,
                    "violation": 0,
                    "score": r["geometry"][4],
                    "obj": r["u"][:4],
                }
                for r in batch
            ]

        original, shared = [], []
        for i, container in enumerate([original, shared]):
            for method in ["random", "nsga2"]:
                batch, _ = search(
                    "oec",
                    method,
                    23,
                    0,
                    6,
                    3,
                    evaluate,
                    lower_bounds=(0.4, 0.85) if i else None,
                )
                container.append([r["geometry"] for r in batch])
            self.assertEqual(container[0][:6], container[1][:6])
        for a, b in zip(original[0], shared[0], strict=True):
            self.assertEqual(a[:4], b[:4])
            self.assertAlmostEqual((a[4] - 0.4) / 0.2, (b[4] - 0.4) / 0.45, places=8)

    def test_nonmonotone(self):
        self.assertIsNone(op.local_order(1, 2, 0))
        self.assertIsNone(op.local_order(2, 1, 1))
        self.assertAlmostEqual(
            op.local_order(*[0.1 + 1 / math.sqrt(n) for n in (4, 8, 16)]), 0.5
        )

    def test_norm_and_doubling(self):
        arc = Arc(np.array([[i, 0, 0] for i in range(3)]), 1)

        def record(sign):
            xyz = np.tile(
                [1 + sign * 0.15, 1.0, 1.0 - sign * 0.05, 1.0, 1.0, 1.0], (3, 1)
            )
            return {
                "arc": arc,
                "mask": "a",
                "xyz": xyz,
                "metrics": {"fire": op.score(arc, xyz)},
            }

        data = [record(k) for k in (1, 1, -1, -1)]
        a = op.forecasts(data)
        self.assertAlmostEqual(a["pool"], 0, places=12)
        self.assertLess(a["cancel_half"], 0)
        self.assertGreater(a["mean_score"], 0)
        self.assertAlmostEqual(
            a["next_double"], a["pool"] + (a["sym_1"] - a["pool"]) / math.sqrt(2)
        )
        self.assertEqual([r["groups"] for r in op.ladder(data, 8)], [4, 2, 1])
        self.assertIsNone(op.ladder(data, 8)[-1]["sd"])
        data[-1]["mask"] = "b"
        with self.assertRaises(ValueError):
            op.combine(data)

    def test_display(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(view.current(Path(tmp))["status"], "waiting")
        self.assertNotIn(
            "</script><script>oops", view.document({"label": "</script><script>oops"})
        )
        with self.assertRaises(ValueError):
            view.live(BIN, {"binary": "other"})


@unittest.skipUnless(BIN.exists(), "Build GemTrace first")
class Native(unittest.TestCase):
    def test_designs(self):
        for _, label, k, pixel, wave in p.methods():
            x = make_flags(pixel=pixel, wave=wave, packet=k)
            a = capture.launch(BIN, x)
            b = capture.launch(BIN, dict(x, threads=2))
            self.assertEqual(a["linear"], b["linear"], label)
            self.assertLess(capture.reduce_record(a)["reconstruction"], 1e-12)

    def test_invalid(self):
        for key, v in [
            ("pixel-sampler", "unknown"),
            ("wave-sampler", "unknown"),
            ("packet-size", 0),
            ("packet-size", 3),
            ("backend", "auto"),
            ("box-width", 0),
            ("light", "uniform"),
            ("spp", 33),
        ]:
            with self.assertRaises(ValueError, msg=key):
                capture.launch(BIN, {**make_flags(), key: v})
        with self.assertRaises(ValueError):
            capture.launch(BIN, dict(make_flags(pixel="sobol"), spp=24))

    def test_store(self):
        with TemporaryDirectory() as tmp:
            m = p.manifest("smoke", 2301, 1, p.specimens(), "test")
            x = make_flags()
            root = Path(tmp)
            with capture.Store(root, m, BIN, 1, None) as store:
                store.limit = 0
                with self.assertRaises(capture.Pause):
                    store.batch([x])
                store.limit = math.inf
                store.batch([x, x])
                self.assertEqual(store.fresh, 1)
            with capture.Store(root, m, None, 2, None, verify=True) as store:
                store.batch([x])
                self.assertEqual(store.fresh, 0)
                raw = next(root.glob("raw/*/*.json.gz"))
                import gzip

                value = json.loads(gzip.decompress(raw.read_bytes()))
                value["seconds"] += 1
                raw.write_bytes(gzip.compress(p.encode(value).encode()))
                with self.assertRaisesRegex(ValueError, "Corrupt"):
                    store.batch([x])
                raw.unlink()
                with self.assertRaisesRegex(ValueError, "Missing"):
                    store.batch([x])

    def test_manifest_guard(self):
        import sys

        with TemporaryDirectory() as tmp:
            cmd = [
                sys.executable,
                "-m",
                "tools.research.firelab",
                "run",
                "--profile",
                "smoke",
                "--out",
                tmp,
                "--binary",
                str(BIN),
                "--hours",
                "0.00000001",
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            self.assertEqual(view.current(Path(tmp))["status"], "paused")
            proc = subprocess.run(
                cmd + ["--seed", "2"], check=False, capture_output=True, text=True
            )
            self.assertIn("Manifest mismatch", proc.stderr)


if __name__ == "__main__":
    unittest.main()
