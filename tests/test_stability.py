"""Regression checks for the four stability studies and the read-only viewer."""

import math
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from tools.research.estimators import Arc
from tools.research.firelab.capture import Store, launch, reduce_record
from tools.research.firelab.optical import combine, forecasts
from tools.research.refine_analysis import rebin
from tools.research.stability import decisions as d
from tools.research.stability import protocol as p
from tools.research.stability import view
from tools.research.stability.optics import references

BINARY = Path(os.getenv("GEMTRACE_BINARY", "build/gemtrace")).resolve()


def design(profile="smoke"):
    return p.manifest(profile, 2401, None, "simulated")


class ProtocolTests(unittest.TestCase):
    def test_plan(self):
        self.assertEqual(p.plan(design("work"))["paths"], 23793795072)
        for name, s in p.PROFILES.items():
            m = design(name)
            self.assertEqual(m["settings"]["stacks"], s.stacks)
            a = p.grid_arms(s)
            self.assertEqual(len({n for _, n in a["matched-spp"]}), 1)
            self.assertEqual(len({w * w * n for w, n in a["matched-paths"]}), 1)
            self.assertTrue(
                all(
                    w % s.sides[0] == 0 and n >= 8 and n % 8 == 0
                    for arm in a.values()
                    for w, n in arm
                )
            )
            self.assertEqual(2 ** (s.chunks.bit_length() - 1), s.chunks)
            self.assertEqual(p.probes(s)[-1], (s.density, 8))
        for k in (1, 17):
            with self.assertRaises(ValueError):
                p.manifest("work", 2401, k, None)

    def test_disjoint_streams(self):
        m = design("work")
        s = p.PROFILES["work"]
        for name in p.CONTROLS_BY_ID:
            for light in p.LIGHTS:
                jobs = [
                    p.flags(m, name, light, s.ref_side, s.chunk, tag, name, b, j)
                    for tag, blocks, count in (
                        ("reference", s.stacks, s.chunks),
                        ("input", s.trials, 4),
                        ("target", s.trials, 8),
                    )
                    for b in range(blocks)
                    for j in range(count)
                ]
                seeds = [x[k] for x in jobs for k in ("seed", "wavelength-seed")]
                self.assertEqual(len(seeds), len(set(seeds)))
        x, y = [p.flags(m, n, "studio", 24, 512, "selection", 1) for n in ("oec-40", "oec-65")]
        self.assertEqual(x["seed"], y["seed"])
        self.assertNotEqual(x["seed"], p.flags(m, "oec-40", "studio", 24, 512, "audit", 1)["seed"])

    def test_guard_limits(self):
        r = {"return": 0.68, "extinction": 0.35, "window": 0.02}
        self.assertFalse(any(d.gate(r).values()))
        for k, dx in (("return", -1e-6), ("extinction", 1e-6), ("window", 1e-6)):
            flags = d.gate({**r, k: r[k] + dx})
            self.assertTrue(flags[k + "_fail"])
            self.assertEqual(sum(flags.values()), 1)

    def test_weight_coverage(self):
        weights = list(d.weight_grid(8))
        simplex = [w for k, w in weights if k == "simplex"]
        self.assertEqual(len(set(simplex)), 165)
        self.assertIn((0.25,) * 4, simplex)
        self.assertEqual(len(weights) - len(simplex), 41)
        for _, w in weights:
            self.assertAlmostEqual(sum(w), 1)
            self.assertGreaterEqual(min(w), 0)

    def test_locked_choice_and_regret(self):
        def case(x, ok=True):
            return dict(components=[x] * 4, eligible=ok)

        w = (0.25,) * 4
        sel = dict(a=case(0.9), b=case(0.6), c=case(1, False))
        audit = dict(a=case(0.4, False), b=case(0.8), c=case(0.5))
        r = d.choose(sel, audit, w)
        self.assertEqual(r["winner"], "a")
        self.assertFalse(r["audit_pass"])
        self.assertIsNone(r["regret"])
        audit["a"]["eligible"] = True
        self.assertAlmostEqual(d.choose(sel, audit, w)["regret"], 0.4)
        self.assertIsNone(d.choose({"a": case(1, False)}, {"a": case(1)}, w)["winner"])
        self.assertEqual(
            d.choose(dict(b=case(0.5), a=case(0.5)), dict(a=case(0), b=case(0)), w)["winner"], "a"
        )

    def test_rebin_by_area_before_scoring(self):
        def arc(side):
            return Arc(np.array([[i, j, 0] for i in range(3) for j in range(side * side)]), side)

        a, b = arc(2), arc(1)
        img = np.tile([[1, 1, 1, 2, 1, 1], [2, 1, 1, 1, 1, 1]], (6, 1)).astype(float)
        self.assertGreater(a.evaluate(img)[0]["fire"], 0)
        self.assertEqual(b.evaluate(rebin(a, img, 2, b, 1))[0]["fire"], 0)
        with self.assertRaises(ValueError):
            rebin(a, img, 2, b, 3)

    def test_independent_ladders_and_finite_targets(self):
        arc = Arc(np.array([[i, 0, 0] for i in range(3)]), 1)

        class Experiment:
            manifest = design()

            def __init__(self):
                self.seen = set()

            def batch(self, jobs):
                results = []
                for j in jobs:
                    self.seen.add(j["seed"])
                    a = (j["seed"] % 71) / 80
                    xyz = np.tile([1 + a, 1.0, 1.0, 1.0, 1.0, 1.0], (3, 1))
                    results.append(dict(mask="x", arc=arc, xyz=xyz, metrics=arc.evaluate(xyz)[0]))
                return results

        db = Experiment()
        out = {k: [] for k in ("depth", "stacks", "forecasts", "prediction")}
        references(db, out, lambda: None)
        self.assertEqual(len(db.seen), 6 * (32 + 24))
        top = [r for r in out["depth"] if r["spp"] == 512]
        self.assertEqual(len(top), 6)
        for r in top:
            v = [
                x["fire"]
                for x in out["stacks"]
                if x["spp"] == 512 and (x["name"], x["light"]) == (r["name"], r["light"])
            ]
            self.assertAlmostEqual(r["se"], abs(v[0] - v[1]) / 2)
        errors = {(r["method"], r["target"]): r for r in out["prediction"][:14]}
        self.assertEqual(errors["pool", "double"]["target_spp"], 256)
        self.assertEqual(errors["pool", "deep"]["target_spp"], 512)
        for case in ("deep", "double"):
            r = errors["pool", case]
            diffs = [
                x["error"]
                for x in out["forecasts"]
                if x["method"] == "pool"
                and x["target"] == case
                and x["name"] == r["name"]
                and x["light"] == r["light"]
            ]
            self.assertAlmostEqual(r["rmse"], np.sqrt(np.mean(np.square(diffs))))
            extra = top[0]["se"] ** 2 if case == "deep" else 0
            self.assertAlmostEqual(r["error_se"] ** 2, np.var(diffs, ddof=1) / 2 + extra)


class StorageTests(unittest.TestCase):
    def test_view_waiting_and_wrong_schema(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual(view.current(root)["status"], "waiting")
            (root / "summary.json").write_text('{"protocol":{"schema":"firelab-1"}}')
            with self.assertRaises(ValueError):
                view.current(root)
        self.assertNotIn("</script><bad>", view.document({"x": "</script><bad>"}))

    def test_native_locks(self):
        for name, expected in (("oec-b0", 0.023529411764705882), ("oec-b2", 0.020588235294117647)):
            stream = [
                p.flags(design(), name, "studio", w, 8, "probe", name, grid=2) for w in (16, 24)
            ]
            a, b = [reduce_record(launch(BINARY, x))["directional"] for x in stream]
            self.assertLessEqual(a["window"], 0.02)
            self.assertAlmostEqual(b["window"], expected, places=13)

    def test_cache_and_forecast(self):
        with TemporaryDirectory() as folder:
            m = design()
            args = Path(folder), m, BINARY, 2, None
            jobs = [p.flags(m, "round-75", "studio", 12, 8, "input", j) for j in range(4)]
            with Store(*args, budget=p.plan(m)) as db:
                captures = db.batch(jobs)
                pred = forecasts(captures)
                y = combine(captures)
                self.assertAlmostEqual(pred["next_double"], y + (pred["sym_1"] - y) / math.sqrt(2))
            with Store(*args, verify=True, budget=p.plan(m)) as db:
                self.assertEqual(forecasts(db.batch(jobs)), pred)
                self.assertEqual(db.fresh, 0)
                first = next((Path(folder) / "raw").rglob("*.json.gz"))
                keep = first.read_bytes()
                first.write_bytes(keep[:19])
                with self.assertRaises((OSError, EOFError, ValueError)):
                    db.batch(jobs)
                first.unlink()
                with self.assertRaisesRegex(ValueError, "Missing"):
                    db.batch(jobs)

    def test_resume_guard(self):
        with TemporaryDirectory() as folder:
            cmd = [
                sys.executable,
                "-m",
                "tools.research.stability",
                "run",
                "--profile",
                "smoke",
                "--binary",
                str(BINARY),
                "--out",
                folder,
                "--hours",
                "1e-10",
            ]
            subprocess.run(cmd, check=True, capture_output=True)
            r = view.current(Path(folder))
            self.assertEqual(r["status"], "paused")
            self.assertFalse((Path(folder) / "complete.json").is_file())
            q = subprocess.run(cmd + ["--seed", "987"], capture_output=True, text=True, check=False)
            self.assertNotEqual(q.returncode, 0)
            self.assertIn("Manifest mismatch", q.stderr)


class ReleaseContracts(unittest.TestCase):
    def test_offline_example(self):
        data = view.current(p.ROOT / "tools" / "reference" / "missing-dir")
        self.assertEqual(data["status"], "waiting")
        import json

        obj = json.loads((p.ROOT / "tools/reference/stability.json").read_text())
        self.assertEqual(obj["status"], "complete")
        m = obj["protocol"]
        self.assertEqual(m["version"], "0.25.0")  # Keep the historical fixture provenance.
        self.assertEqual(m["schema"], p.SCHEMA)
        self.assertEqual(obj["plan"], p.plan(m))
        self.assertLessEqual(obj["counts"]["paths"], obj["plan"]["paths"])
        self.assertLess(obj["counts"]["max_fire_error"], 2e-12)
        self.assertEqual(len(obj["prediction"]), 84)
        for r in obj["feasibility"]:
            self.assertAlmostEqual(sum(r["components"]) / 4, r["score"])
            self.assertEqual(r["passed"], r["failed"] == 0)
            self.assertEqual(r["guarded"], r["passed"] and r["dense_pass"])
            self.assertEqual(r["eligible"], r["extinction_fail"] == 0 and r["dense_pass"])
        for case, expected in (("oec-b0", False), ("oec-b2", True)):
            probes = [r for r in obj["probes"] if r["name"] == case]
            self.assertTrue(probes[0]["window_pass"])
            self.assertFalse(probes[1]["window_pass"])
            self.assertEqual(probes[-1]["window_pass"], expected)

    def test_work_budget_and_balanced_counts(self):
        for s in p.PROFILES.values():
            counts = {v[2] for v in p.stages(s).values()}
            self.assertEqual(counts, {s.repeats})
        m = design("work")
        self.assertEqual(p.plan(m)["arcs"], 9072)
        self.assertEqual(m["settings"]["chunks"] * m["settings"]["chunk"], 262144)
        self.assertEqual(m["settings"]["stacks"], 3)
        self.assertEqual(p.probes(p.PROFILES["work"])[-1], (96, 8))

    @unittest.skipIf(sys.platform == "win32", "Linux workday launcher")
    def test_live_lock_and_status(self):
        import fcntl

        from tools.research.stability.__main__ import has_writer

        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertFalse(has_writer(root))
            with (root / ".stability.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                self.assertTrue(has_writer(root))
                cmd = [
                    sys.executable,
                    "-m",
                    "tools.research.stability",
                    "start",
                    "--out",
                    folder,
                    "--binary",
                    str(BINARY),
                ]
                q = subprocess.run(cmd, capture_output=True, text=True, check=False)
                self.assertNotEqual(q.returncode, 0)
                self.assertIn("Another writer", q.stderr)
            self.assertFalse(has_writer(root))


if __name__ == "__main__":
    unittest.main()
