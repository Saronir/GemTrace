#!/usr/bin/env python3
"""Time matched software-HIP and HIP RT rocking GIFs on one gfx1201 device."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import itertools
import math
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile

if __package__:
    from . import film
else:
    import film

BINARY = film.ROOT / "build-hiprt/gemtrace"
PROFILES = {
    "quick": dict(
        side=128,
        spp=32,
        strata=2,
        seconds=2,
        fps=25,
        cut="n2",
        light="studio",
        rounds=2,
        warmup=1,
    ),
    "work": dict(
        side=256,
        spp=128,
        strata=4,
        seconds=4,
        fps=25,
        cut="both",
        light="both",
        rounds=4,
        warmup=2,
    ),
    "film": dict(
        side=512,
        spp=256,
        strata=8,
        seconds=8,
        fps=50,
        cut="steep",
        light="studio",
        rounds=4,
        warmup=2,
    ),
}
METHODS = ("software", "hiprt")
CLOCKS = ("device_ms", "trace_ms", "pipeline_ms", "total_ms")


def command(args):
    """Keep stderr, especially HIP driver and compiler diagnostics."""
    result = subprocess.run(list(map(str, args)), text=True, capture_output=True)
    if result.returncode:
        raise RuntimeError(
            f"{args[0]} exited {result.returncode}\n{result.stdout[-1200:]}\n{result.stderr[-2400:]}"
        )
    return result.stdout


def select_device(binary, requested):
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "devices.json"
        command([binary, "devices", "--output", path])
        info = film.read(path)
    if info.get("hiprt_film") != 1 or not info.get("hip_compiled"):
        raise ValueError("Use the experimental binary from bash tools/build_hiprt.sh")
    if info.get("hip_runtime_error"):
        raise RuntimeError(info["hip_runtime_error"])
    devices = [
        d
        for d in info["devices"]
        if d["architecture"].split(":")[0] == "gfx1201"
        and (requested is None or requested == d["id"])
    ]
    if len(devices) != 1:
        raise ValueError(
            "Select one accessible gfx1201 GPU with --device ID. "
            "Check build-hiprt/gemtrace devices. No CPU fallback."
        )
    return devices[0], info["version"]


def encode_gif(plan, source, target):
    """Exact centisecond delays. Reuse the symmetric return sweep without holding either turn."""
    if plan.fps not in (25, 50):
        raise ValueError("GIF benchmark needs 25 or 50 fps")
    with tempfile.TemporaryDirectory(dir=target.parent) as name:
        tmp = Path(name)
        for frame, index in enumerate(plan.timeline()):
            (tmp / f"{frame:05d}.png").symlink_to(
                (source / f"{index:05d}.png").resolve(strict=True)
            )
        common = [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-xerror",
            "-filter_threads",
            "1",
            "-filter_complex_threads",
            "1",
            "-framerate",
            plan.fps,
            "-threads",
            "1",
            "-i",
            tmp / "%05d.png",
        ]
        # Two passes bound memory even for long films. Include palette work
        # in encode time, never in the primary transport measurement.
        command(
            [
                *common,
                "-vf",
                "palettegen=reserve_transparent=0",
                "-frames:v",
                "1",
                "-threads",
                "1",
                "-update",
                "1",
                tmp / "palette.png",
            ]
        )
        command(
            [
                *common,
                "-i",
                tmp / "palette.png",
                "-lavfi",
                "paletteuse=dither=bayer:bayer_scale=3",
                "-threads",
                "1",
                "-loop",
                "0",
                "-final_delay",
                100 // plan.fps,
                tmp / "loop.gif",
            ]
        )
        (tmp / "loop.gif").replace(target)


def paired_order(plan, rounds):
    # Alternate first method for each scene. Rotate the scene order as well.
    clips = plan.clips
    for r in range(rounds):
        for i in range(len(clips)):
            index = (i + r) % len(clips)
            methods = METHODS if (r + index) % 2 == 0 else METHODS[::-1]
            for method in methods:
                yield r + 1, clips[index], method, methods[0]


def renderer_args(binary, device, plan, clip, method, root, dest, warmup):
    # Reuse the frozen geometry, lights and sampling flags of the film runner.
    args = plan.command(binary, 0, *clip, 0, dest)
    options = dict(zip(args[2::2], args[3::2]))
    del options["--shutter-elevations"]
    options.update(
        {
            "--hip-film": str(root / "angles.txt"),
            "--device": str(device["id"]),
            "--traversal": method,
            "--warmup": str(warmup),
        }
    )
    return [*args[:2], *itertools.chain.from_iterable(options.items())]


def read_times(path, plan, device, method, warmup):
    """Reject incomplete or mislabelled timers. Do not compare optical outputs."""
    with path.open(newline="") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != plan.unique + warmup:
        raise ValueError(f"Incomplete timing series: {path}")
    for i, row in enumerate(rows):
        phase = "warmup" if i < warmup else "timed"
        expected = plan.unique // 2 if i < warmup else i - warmup
        if (
            row["phase"] != phase
            or int(row["frame"]) != expected
            or row["traversal"] != method
            or int(row["device"]) != device["id"]
            or row["pci"] != device["pci_bus_id"]
            or row["arch"] != device["architecture"]
            or int(row["rtip"]) != (31 if method == "hiprt" else 0)
            or int(row["paths"]) != plan.side**2 * plan.spp
        ):
            raise ValueError(
                f"Wrong renderer, GPU, frame or ray budget in {path}, row {i+1}"
            )
        for k in ("setup_ms", "device_ms", "trace_ms", "replay_ms", "png_ms"):
            value = float(row[k])
            if not (math.isfinite(value) and value >= 0) or (
                not value and k in ("device_ms", "trace_ms")
            ):
                raise ValueError(f"Bad {k} in {path}, row {i+1}")
    measured = rows[warmup:]
    totals = {
        k: sum(float(row[k]) for row in measured)
        for k in ("device_ms", "trace_ms", "replay_ms", "png_ms")
    }
    totals.update(
        {
            k: sum(int(row[k]) for row in measured)
            for k in ("paths", "surface_hits", "replayed_pixels", "float_errors")
        }
    )
    return dict(
        setup_ms=float(rows[0]["setup_ms"]),
        driver=rows[0]["driver"],
        hiprtc=rows[0]["hiprtc"],
        warmup_ms=sum(float(row["trace_ms"]) for row in rows[:warmup]),
        **totals,
    )


def run_trial(binary, device, plan, root, warmup, r, clip, method, first):
    scene = "-".join(clip)
    name = f"{scene}-{r:02d}-{method}"
    work = root / name
    dest = root / f"{scene}-{method}.gif"
    args = renderer_args(binary, device, plan, clip, method, root, work, warmup)
    begin = time.perf_counter()
    command(args)
    render_ms = (time.perf_counter() - begin) * 1000
    metrics = read_times(work / "timings.csv", plan, device, method, warmup)
    begin = time.perf_counter()
    encode_gif(plan, work, dest)
    gif_ms = (time.perf_counter() - begin) * 1000
    # Keep all per-frame timers and the latest GIF per case. Only remove the
    # known transient PNGs we just rendered in the worker's new directory.
    (work / "timings.csv").rename(root / "frames" / (name + ".csv"))
    for i in range(plan.unique):
        (work / f"{i:05d}.png").unlink()
    work.rmdir()
    return dict(
        scene=scene,
        round=r,
        first=first,
        method=method,
        **metrics,
        gif_ms=gif_ms,
        pipeline_ms=metrics["trace_ms"] + metrics["png_ms"] + gif_ms,
        total_ms=render_ms + gif_ms,
        mpaths_s=metrics["paths"] / metrics["trace_ms"] / 1000,
    )


def ratios(rows, minimum):
    """Pair entire clips. Frames share samples and are not independent repeats."""
    results = {}
    for scene in sorted({row["scene"] for row in rows}):
        trials = [row for row in rows if row["scene"] == scene]
        order = sorted({row["round"] for row in trials})
        by_key = {(row["round"], row["method"]): row for row in trials}
        if len(trials) != len(by_key) or set(by_key) != set(
            itertools.product(order, METHODS)
        ):
            raise ValueError("Unpaired or duplicate measurements")
        pairs = []
        for r in order:
            a, b = [by_key[(r, k)] for k in METHODS]
            if a["first"] not in METHODS or any(
                a[k] != b[k] for k in ("paths", "first", "driver", "hiprtc")
            ):
                raise ValueError("Unmatched trials")
            if not all(
                math.isfinite(x[k]) and x[k] > 0 for x in (a, b) for k in CLOCKS
            ):
                raise ValueError("Invalid timing interval")
            pairs.append(
                dict(round=r, first=a["first"], **{k: a[k] / b[k] for k in CLOCKS})
            )
        medians = {k: statistics.median(p[k] for p in pairs) for k in CLOCKS}
        wins = sum(p["trace_ms"] > 1 for p in pairs)
        groups = [[p["trace_ms"] for p in pairs if p["first"] == k] for k in METHODS]
        if len(pairs) < 4 or len(groups[0]) != len(groups[1]):
            status = "preliminary"
        elif (
            medians["trace_ms"] >= minimum
            and medians["pipeline_ms"] > 1
            and wins >= 0.75 * len(pairs)
            and all(statistics.median(group) > 1 for group in groups)
        ):
            status = "candidate for validation"
        else:
            status = "below target"
        results[scene] = dict(
            pairs=pairs, median_speedup=medians, trace_wins=wins, status=status
        )
    return results


def display(report):
    print("\nMedian paired speedup (software HIP time / HIP RT time)")
    print(
        f"{'Scene':20} {'Device':>8} {'Trace':>8} {'With GIF':>10} {'All-in':>8}   Wins"
    )
    for scene, data in report["scenes"].items():
        values = [data["median_speedup"][k] for k in CLOCKS]
        print(
            f"{scene:20} {values[0]:7.2f}x {values[1]:7.2f}x {values[2]:9.2f}x {values[3]:7.2f}x"
            f"   {data['trace_wins']}/{len(data['pairs'])}  {data['status']}"
        )
    print(
        f"Trace target {report['minimum']:.2f}x. Performance screen only. Optical validation pending."
    )


def settings(args):
    opts = PROFILES[args.profile].copy()
    for k in opts:
        if getattr(args, k) is not None:
            opts[k] = getattr(args, k)
    rounds, warmup = opts.pop("rounds"), opts.pop("warmup")
    if (
        not 2 <= rounds <= 40
        or rounds % 2
        or not 1 <= warmup <= 100
        or not 1 < args.minimum <= 100
    ):
        raise ValueError(
            "Use 2..40 even rounds, 1..100 warmups and a speedup target above 1, at most 100"
        )
    return film.Plan(**opts, backend="hip", seed=args.seed), rounds, warmup


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("plan", "run", "report"))
    p.add_argument("--profile", choices=PROFILES, default="quick")
    p.add_argument("--binary", type=Path, default=BINARY)
    p.add_argument("--out", type=Path)
    p.add_argument("--device", type=int)
    p.add_argument(
        "--minimum",
        type=float,
        default=1.25,
        help="Provisional trace speedup threshold",
    )
    p.add_argument("--cut", choices=["both", *film.CUTS])
    p.add_argument("--light", choices=["both", *film.LIGHTS])
    p.add_argument("--fps", type=int, choices=[25, 50])
    p.add_argument("--seed", type=int, default=3001)
    for arg in ("rounds", "warmup", "side", "seconds", "spp", "strata"):
        p.add_argument("--" + arg, type=int)
    args = p.parse_args(argv)
    root = (args.out or film.ROOT / "results" / ("hiprt-" + args.profile)).resolve()
    if args.action == "report":
        display(film.read(root / "summary.json"))
        return
    plan, rounds, warmup = settings(args)
    jobs = 2 * rounds * len(plan.clips)
    paths = jobs * plan.unique * plan.side**2 * plan.spp
    print(
        f"{plan.side}², {plan.spp} spp, {plan.strata} shutter samples, {plan.fps} fps, "
        f"{plan.seconds}s, {plan.unique} traced exposures per clip"
    )
    print(
        f"{jobs} runs, {rounds} pairs per scene, {paths:,} timed paths + {warmup} warmup frames/run"
    )
    print(f"Scenes {', '.join(film.names(plan))}\nOutput {root}", flush=True)
    if args.action == "plan":
        return
    if root.exists():
        raise ValueError(
            "Pick a fresh --out directory. Use report to read the previous run."
        )
    binary = args.binary.resolve(strict=True)
    device, version = select_device(binary, args.device)
    ffmpeg = command(["ffmpeg", "-version"]).splitlines()[0]
    filters = command(["ffmpeg", "-hide_banner", "-filters"])
    if not all(k in filters for k in ("palettegen", "paletteuse")):
        raise ValueError(
            "This benchmark requires FFmpeg with palettegen and paletteuse"
        )
    root.mkdir(parents=True)
    (root / "frames").mkdir()
    print(f"GPU {device['id']} · {device['name']} · {device['pci_bus_id']}")
    manifest = dict(
        schema="hiprt-film-1",
        hiprt="3.2.0.ceba893",
        version=version,
        device=device,
        ffmpeg=ffmpeg,
        plan=asdict(plan),
        rounds=rounds,
        warmup=warmup,
        minimum=args.minimum,
        binary_sha256=film.digest(binary),
        cuts=film.CUTS,
        radius_mm=film.RADIUS,
        yaw=film.YAW,
        profile=args.profile,
        start_utc=datetime.now(timezone.utc).isoformat(),
    )
    film.atomic(root / "manifest.json", manifest)
    film.atomic(root / "schedule.csv", plan.schedule())
    angles = "".join(
        " ".join(map(str, plan.angles(i))) + "\n" for i in range(plan.unique)
    )
    film.atomic(root / "angles.txt", angles)
    results = []
    with (root / "trials.csv").open("x", newline="") as f:
        for j, job in enumerate(paired_order(plan, rounds), 1):
            r, clip, method, first = job
            if (
                film.digest(binary) != manifest["binary_sha256"]
                or (root / "angles.txt").read_text() != angles
            ):
                raise ValueError("Binary or schedule changed during run")
            print(f"[{j}/{jobs}] {'-'.join(clip)} {method} pair {r}", flush=True)
            row = run_trial(binary, device, plan, root, warmup, *job)
            if not results:
                writer = csv.DictWriter(f, fieldnames=list(row))
                writer.writeheader()
            results.append(row)
            writer.writerow(row)
            f.flush()
            print(
                f"  {row['mpaths_s']:.2f} Mpaths/s · {row['trace_ms']/1000:.3f}s trace · "
                f"{row['gif_ms']/1000:.3f}s GIF · {row['replayed_pixels']} replay pixels",
                flush=True,
            )
    report = dict(minimum=args.minimum, scenes=ratios(results, args.minimum))
    film.atomic(root / "summary.json", report)
    display(report)
    with zipfile.ZipFile(root / "timings.zip", "x", zipfile.ZIP_DEFLATED) as z:
        for path in [
            root / k
            for k in (
                "manifest.json",
                "summary.json",
                "angles.txt",
                "schedule.csv",
                "trials.csv",
            )
        ] + sorted((root / "frames").glob("*.csv")):
            z.write(path, path.relative_to(root))
    print("Timing package", root / "timings.zip")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, KeyError) as exc:
        sys.exit(f"Benchmark stopped: {exc}")
