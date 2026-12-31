"""Rocking film contracts. The small integration case needs the CPU build and FFmpeg."""

import contextlib
import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import archive_versions, film, film_view

BINARY = ROOT / "build/gemtrace"


class Timeline(unittest.TestCase):
    def test_periodic(self):
        for fps in (24, 30, 60):
            p = film.Plan(fps=fps)
            self.assertEqual(p.unique, 4 * fps + 1)
            self.assertEqual(p.total, 4 * p.unique)
            timeline = p.timeline()
            self.assertEqual(timeline.count(0), 1)
            self.assertEqual(timeline.count(p.unique - 1), 1)
            self.assertEqual(timeline[1:], timeline[:0:-1])
            self.assertTrue(
                all(abs(timeline[i] - timeline[i - 1]) == 1 for i in range(p.frames))
            )
            self.assertAlmostEqual(p.tilt(0), 0.25)
            self.assertAlmostEqual(p.tilt(4 * fps), 7.75)
            for i in range(1, p.unique):
                for a, b in zip(p.angles(i), reversed(p.angles(p.frames - i))):
                    self.assertAlmostEqual(a, b, places=11)

    def test_schedule(self):
        p = film.Plan()
        rows = list(csv.DictReader(io.StringIO(p.schedule())))
        self.assertEqual(len(rows), 480)
        self.assertEqual(p.total * p.side**2 * p.spp, 64692944896)
        self.assertEqual(len(film.movie_layouts(p)), 7)
        self.assertEqual(rows[-1]["source"], "1")
        self.assertEqual(
            json.loads(rows[-1]["shutter_elevations_deg"]), p.angles(1)[::-1]
        )
        self.assertAlmostEqual(float(rows[-1]["time_s"]), 8 - 1 / 60)
        self.assertEqual(film.Plan(shutter=0).angles(113), [90 - p.tilt(113)] * 8)

    def test_design_and_light_pairing(self):
        p = film.Plan()

        def settings(cut, light):
            a = p.command("gemtrace", 0, cut, light, 30, "movie.png")[2:]
            return dict(zip(a[::2], a[1::2]))

        a = settings("n2", "studio")
        b = settings("steep", "studio")
        self.assertEqual({k for k in a if a[k] != b[k]}, {"--pavilion", "--lower-half"})
        self.assertEqual(
            dict(a, **{"--light": "stripboxes"}), settings("n2", "stripboxes")
        )
        self.assertEqual(a["--camera-distance"], "14.75")
        self.assertEqual(a["--roulette"], "keep-tir")
        self.assertEqual(film.Plan(backend="hip").roulette, "standard")
        self.assertEqual(len(film.movie_layouts(film.Plan(light="studio"))), 3)
        self.assertEqual(len(film.movie_layouts(film.Plan(cut="n2"))), 2)

    def test_bounds(self):
        for args in [
            dict(side=17),
            dict(spp=8, strata=2),
            dict(strata=0),
            dict(fps=59),
            dict(seconds=0),
            dict(shutter=float("nan")),
            dict(seed=2**64),
            dict(backend="auto"),
            dict(start=0),
            dict(end=25),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                film.Plan(**args)

    def test_http_ranges(self):
        for header, expected in [
            (None, (0, 9)),
            ("bytes=0-0", (0, 0)),
            ("bytes=-3", (7, 9)),
            ("bytes=3-22", (3, 9)),
            ("bytes=6-", (6, 9)),
        ]:
            self.assertEqual(film_view.byte_range(header, 10), expected)
        for header in ("bytes=10-", "bytes=7-4", "bytes=0-1,4-6", "bytes=-0", "other"):
            with self.assertRaises(ValueError):
                film_view.byte_range(header, 10)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(film_view.snapshot(Path(d))["phase"], "waiting")


@unittest.skipUnless(BINARY.is_file(), "Build gemtrace first")
class Renderer(unittest.TestCase):
    def test_bad_shutter(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "invalid.png"
            for angles in ("44,", "nan", "4,8,9", ",3", "21,92", "43,,41"):
                r = subprocess.run(
                    [
                        str(BINARY),
                        "render",
                        "--spp",
                        "16",
                        "--width",
                        "16",
                        "--height",
                        "16",
                        "--shutter-elevations",
                        angles,
                        "--output",
                        str(out),
                    ],
                    capture_output=True,
                )
                self.assertNotEqual(r.returncode, 0)
                self.assertFalse(out.exists())

    @unittest.skipUnless(
        os.name == "posix" and shutil.which("ffmpeg") and shutil.which("ffprobe"),
        "Needs a POSIX system with FFmpeg",
    )
    def test_rocking_clip_and_recovery(self):
        try:
            film.require_encoder()
        except ValueError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(
            io.StringIO()
        ):
            root = Path(d)
            args = [
                "--out",
                d,
                "--side",
                "16",
                "--seconds",
                "1",
                "--fps",
                "24",
                "--cut",
                "n2",
                "--light",
                "studio",
                "--spp",
                "8",
                "--strata",
                "1",
                "--threads",
                "2",
            ]
            film.main(["pilot", *args])
            self.assertFalse(film.active(root))
            self.assertEqual(film_view.snapshot(root)["done"], 3)
            with self.assertRaisesRegex(ValueError, "other settings"):
                film.main(["run", *args, "--seed", "2"])
            film.main(["run", *args])
            info = film_view.snapshot(root)
            self.assertEqual(
                (info["phase"], info["new"], info["movies"]),
                ("verified", 10, ["n2-studio"]),
            )
            png, report = film.locations(root, "n2-studio", 0)
            self.assertEqual(film.read(report)["report"]["statistics"]["paths"], 2048)
            digest = film.digest(png)
            png.write_bytes(b"bad frame")
            with self.assertRaisesRegex(ValueError, "Damaged"):
                film.verify(root)
            film.main(["run", *args])
            self.assertEqual(film_view.snapshot(root)["new"], 1)
            self.assertEqual(film.digest(png), digest)
            film.verify(root)
            (root / "schedule.csv").write_text("")
            with self.assertRaisesRegex(ValueError, "schedule"):
                film.verify(root)


@unittest.skipUnless(Path("/proc/self/fd").is_dir(), "Linux process checks")
class Archive(unittest.TestCase):
    def test_preview_active_paths_and_restore(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(
            io.StringIO()
        ):
            dev = Path(d) / "dev"
            dev.mkdir()
            kept = [
                "GemTrace",
                "other",
                "GemTrace-v0.30.0",
                "GemTrace-v0.23.0-local",
                "GemTrace-backup-20261229-010203",
                "GemTrace-v0.25.0",
                "GemTrace-v0.26.0",
            ]
            for name in kept:
                (dev / name).mkdir()
            (dev / "GemTrace-v0.25.0/.git").mkdir()
            (dev / "GemTrace-v0.27.0").symlink_to(
                dev / "other", target_is_directory=True
            )
            old = dev / "GemTrace-v0.29.0"
            old.mkdir()
            (old / "data").write_bytes(b"keep this run")
            with (dev / "GemTrace-v0.26.0/active.log").open("w"):
                archive_versions.move(dev)
                self.assertTrue(old.is_dir())
                self.assertFalse((dev.parent / "archive").exists())
                dst = archive_versions.move(dev, True)
                self.assertFalse(old.is_dir())
                self.assertEqual([f.name for f in dst.iterdir()], [old.name])
                self.assertTrue(all((dev / p).is_dir() for p in kept))
                self.assertTrue((dev / "GemTrace-v0.27.0").is_symlink())
                old.mkdir()
                archive_versions.move(dev, True, restore=dst)
                self.assertTrue((dst / old.name).is_dir())
                old.rmdir()
                archive_versions.move(dev, True, restore=dst)
                self.assertEqual((old / "data").read_bytes(), b"keep this run")


if __name__ == "__main__":
    unittest.main()
