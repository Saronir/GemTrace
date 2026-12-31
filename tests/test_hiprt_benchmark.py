"""Accounting and CLI checks only, independent of the GPU or any optical reference."""

import contextlib
import csv
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import benchmark_hiprt as bench
from tools.film import Plan

GPU = dict(id=1, architecture="gfx1201", pci_bus_id="0000:03:00.0", name="test fixture")


class Benchmark(unittest.TestCase):
    def test_equal_budgets_and_order(self):
        p = Plan(backend="hip", fps=25, seconds=2)
        self.assertEqual((p.frames, p.unique), (50, 26))
        for clip in p.clips:
            runs = [job for job in bench.paired_order(p, 4) if job[1] == clip]
            self.assertEqual([job[2] for job in runs[::2]].count("hiprt"), 2)
            for j in range(0, 8, 2):
                a, b = runs[j : j + 2]
                self.assertEqual({a[2], b[2]}, set(bench.METHODS))

                def options(method):
                    args = bench.renderer_args(
                        "gemtrace", GPU, p, clip, method, Path("."), "test", 2
                    )
                    return dict(zip(args[2::2], args[3::2]))

                x, y = options(a[2]), options(b[2])
                self.assertEqual([k for k in x if x[k] != y[k]], ["--traversal"])
                self.assertEqual(x["--device"], "1")
                self.assertEqual(x["--backend"], "hip")
                self.assertNotIn("--shutter-elevations", x)

    def test_decision_uses_pairs_not_frames(self):
        def status(t, with_gif=1.1):
            rows = []
            for i, speed in enumerate(t):
                for method in bench.METHODS:
                    a = method == "software"
                    rows.append(
                        dict(
                            scene="n2",
                            round=i + 1,
                            method=method,
                            first=bench.METHODS[i % 2],
                            paths=4096,
                            driver=7,
                            hiprtc="9.0",
                            device_ms=3 if a else 1,
                            trace_ms=10 * speed if a else 10,
                            pipeline_ms=30 * with_gif if a else 30,
                            total_ms=100,
                        )
                    )
            return bench.ratios(rows, 1.25)["n2"]["status"]

        self.assertEqual(status([2, 2]), "preliminary")
        self.assertEqual(status([1.3, 1.3, 1.4, 1.5]), "candidate for validation")
        self.assertEqual(status([1.2] * 4), "below target")
        self.assertEqual(status([2, 0.9, 2, 1.05]), "below target")
        self.assertEqual(status([2] * 4, 0.95), "below target")

    def test_no_device_is_not_a_timing(self):
        def cpu_only(args):
            Path(args[-1]).write_text(
                json.dumps(dict(hip_compiled=True, hiprt_film=1, devices=[]))
            )

        with patch.object(bench, "command", cpu_only), self.assertRaisesRegex(
            ValueError, "gfx1201"
        ):
            bench.select_device(Path("test"), None)

    def test_timer_pipeline_with_synthetic_rows(self):
        # Mock both boundaries. No synthetic rate is published or treated as hardware evidence.
        def fixture(args):
            flags = dict(zip(args[2::2], args[3::2]))
            output = Path(flags["--output"])
            output.mkdir()
            engine = flags["--traversal"]
            n = len(Path(flags["--hip-film"]).read_text().splitlines())
            with (output / "timings.csv").open("w", newline="") as stream:
                w = csv.writer(stream)
                w.writerow(
                    "phase frame traversal device pci arch driver hiprtc rtip setup_ms device_ms trace_ms replay_ms png_ms paths surface_hits replayed_pixels float_errors".split()
                )
                for j in range(-1, n):
                    w.writerow(
                        [
                            "warmup" if j < 0 else "timed",
                            n // 2 if j < 0 else j,
                            engine,
                            1,
                            GPU["pci_bus_id"],
                            "gfx1201",
                            70000000,
                            "9.0",
                            31 if engine == "hiprt" else 0,
                            5000,
                            1,
                            999 if j < 0 else 2,
                            0.25,
                            0.75,
                            128 * 128 * 32,
                            8000,
                            4,
                            4,
                        ]
                    )
                    if j >= 0:
                        (output / f"{j:05d}.png").touch()
            return ""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "trial"

            def run(args):
                if args[0] == "ffmpeg":
                    return "ffmpeg paletteuse palettegen"
                return fixture(args)

            with patch.object(
                bench, "select_device", return_value=(GPU, "fixture")
            ), patch.object(bench, "command", run), patch.object(
                bench, "encode_gif"
            ), contextlib.redirect_stdout(
                io.StringIO()
            ):
                bench.main(["run", "--out", str(root), "--binary", sys.executable])
                bench.main(["report", "--out", str(root)])
            with (root / "trials.csv").open() as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 4)
            self.assertEqual(float(rows[0]["trace_ms"]), 52)
            self.assertEqual(int(rows[0]["replayed_pixels"]), 104)
            self.assertEqual(float(rows[0]["warmup_ms"]), 999)
            with zipfile.ZipFile(root / "timings.zip") as package:
                self.assertEqual(
                    len([p for p in package.namelist() if p.startswith("frames/")]), 4
                )
            log = next((root / "frames").glob("*hiprt.csv"))
            log.write_text(log.read_text().replace(",hiprt,", ",software,"))
            with self.assertRaises(ValueError):
                bench.read_times(
                    log,
                    Plan(fps=25, seconds=2, side=128, spp=32, strata=2),
                    GPU,
                    "hiprt",
                    1,
                )


if __name__ == "__main__":
    unittest.main()
