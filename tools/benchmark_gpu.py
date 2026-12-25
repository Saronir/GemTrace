#!/usr/bin/env python3
"""Measure actual CPU-double, HIP-double and HIP-float GemTrace renders.

Requires Python's standard library and a HIP-enabled GemTrace executable with
an accessible GPU. No host emulation or CPU fallback is used for HIP cases.
Run `make gpu-check` separately before benchmarking. See docs/gpu-benchmark.md.
"""
from __future__ import annotations

import argparse
from array import array
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import shlex
import statistics
import subprocess
import sys
import tempfile
import time


SOURCE = Path(__file__).resolve().parents[1]
CASES = (("cpu-double", "cpu", "double"), ("hip-double", "hip", "double"),
         ("hip-float", "hip", "float"))
TERMINATIONS = ("escaped", "roulette_terminated", "depth_terminated",
                "absorbed_underflow", "medium_errors")
Y_WEIGHTS = (0.2126729, 0.7151522, 0.0721750)
MAX_DEPTH = 192
LOG_TAIL_BYTES = 8192
LOG_TAIL_LINES = 20
SCENE_RENDER = {"yaw": 25, "elevation": 65, "fov": 30, "exposure": 0,
                "mode": "beauty", "light": "studio", "background": "dark",
                "polarization": "on", "analyzer": None, "illuminant": "d65",
                "absorption_scale": 1, "dispersion_scale": 1}
CSV_FIELDS = (
    "phase", "repeat", "case", "seed", "width", "height", "spp", "max_depth",
    "backend", "precision", "device_id", "device_name", "device_architecture",
    "pci_bus_id", "threads", "gpu_batch_spp", "render_seconds",
    "subprocess_wall_seconds", "paths", "primary_hits", "surface_hits", "tir_events",
    *TERMINATIONS, "pfm_min", "pfm_max", "mean_linear_Y",
    "relative_rms_vs_cpu_double", "mean_Y_difference_vs_cpu_double",
    "relative_mean_Y_difference_vs_cpu_double", "max_abs_vs_cpu_double",
    "render_speedup_vs_cpu_double", "wall_speedup_vs_cpu_double",
    "png", "pfm", "metadata", "log",
)


class BenchmarkError(RuntimeError):
    pass


@dataclass
class PfmImage:
    width: int
    height: int
    pixels: array
    scale: float
    minimum: float
    maximum: float
    mean_y: float


def read_pfm(path, expected_size=None):
    """Read RGB float32 PFM, retaining its bottom-to-top row order.

    All compared files use the same row order. Scale and endianness are applied
    numerically, with no tone mapping, clipping, image enhancement or denoising.
    """
    path = Path(path)
    try:
        with path.open("rb") as stream:
            def header_line():
                for _ in range(32):
                    line = stream.readline(4096)
                    if not line or len(line) == 4096:
                        raise BenchmarkError(f"Invalid PFM header: {path}")
                    if line.strip() and not line.lstrip().startswith(b"#"):
                        return line.strip()
                raise BenchmarkError(f"Too many PFM header comments: {path}")

            if header_line() != b"PF":
                raise BenchmarkError(f"Expected an RGB PFM file: {path}")
            width, height = map(int, header_line().split())
            signed_scale = float(header_line())
            if not 1 <= width <= 8192 or not 1 <= height <= 8192:
                raise BenchmarkError(f"Invalid PFM dimensions: {path}")
            if expected_size is not None and (width, height) != expected_size:
                raise BenchmarkError(f"PFM dimensions disagree with the requested render: {path}")
            if not math.isfinite(signed_scale) or signed_scale == 0:
                raise BenchmarkError(f"Invalid PFM scale: {path}")
            expected_bytes = width * height * 3 * 4
            data = stream.read(expected_bytes + 1)
            if len(data) != expected_bytes:
                raise BenchmarkError(f"PFM payload has the wrong length: {path}")
    except (OSError, ValueError) as exc:
        raise BenchmarkError(f"Cannot read PFM {path}: {exc}") from exc
    pixels = array("f")
    if pixels.itemsize != 4:
        raise BenchmarkError("This Python platform does not provide four-byte array floats.")
    pixels.frombytes(data)
    del data
    file_order = "little" if signed_scale < 0 else "big"
    if sys.byteorder != file_order:
        pixels.byteswap()
    scale = abs(signed_scale)
    minimum, maximum = math.inf, -math.inf
    for raw in pixels:
        value = float(raw) * scale
        if not math.isfinite(value):
            raise BenchmarkError(f"PFM contains a nonfinite channel value: {path}")
        minimum, maximum = min(minimum, value), max(maximum, value)
    mean_y = math.fsum(
        (Y_WEIGHTS[0] * pixels[i] + Y_WEIGHTS[1] * pixels[i + 1] +
         Y_WEIGHTS[2] * pixels[i + 2]) * scale
        for i in range(0, len(pixels), 3)
    ) / (width * height)
    if not math.isfinite(mean_y):
        raise BenchmarkError(f"PFM mean luminance is nonfinite: {path}")
    return PfmImage(width, height, pixels, scale, minimum, maximum, mean_y)


def compare_images(reference, candidate):
    if (reference.width, reference.height) != (candidate.width, candidate.height):
        raise BenchmarkError("Cannot compare images of different dimensions.")
    # Normalize before squaring to avoid overflow for otherwise finite inputs.
    normalizer = max(abs(reference.minimum), abs(reference.maximum),
                     abs(candidate.minimum), abs(candidate.maximum))
    if normalizer == 0:
        absolute_rms = reference_rms = maximum_error = 0.0
        relative_rms = 0.0
    else:
        def pairs():
            return zip((float(x) * reference.scale / normalizer for x in reference.pixels),
                       (float(x) * candidate.scale / normalizer for x in candidate.pixels))
        squared_error = math.fsum((b - a) ** 2 for a, b in pairs())
        squared_reference = math.fsum(a * a for a, _ in pairs())
        count = len(reference.pixels)
        absolute_rms = normalizer * math.sqrt(squared_error / count)
        reference_rms = normalizer * math.sqrt(squared_reference / count)
        maximum_error = normalizer * max(abs(b - a) for a, b in pairs())
        relative_rms = (math.sqrt(squared_error / squared_reference)
                        if squared_reference else (0.0 if not squared_error else None))
    y_difference = candidate.mean_y - reference.mean_y
    relative_y = y_difference / abs(reference.mean_y) if reference.mean_y else (
        0.0 if y_difference == 0 else None)
    result = {"relative_rms": relative_rms, "absolute_rms": absolute_rms,
              "reference_rms": reference_rms, "mean_Y_reference": reference.mean_y,
              "mean_Y_candidate": candidate.mean_y, "mean_Y_difference": y_difference,
              "relative_mean_Y_difference": relative_y, "max_abs": maximum_error,
              "normalization": "defined" if relative_rms is not None else "undefined_zero_reference"}
    if any(isinstance(value, float) and not math.isfinite(value) for value in result.values()):
        raise BenchmarkError("Image comparison produced a nonfinite metric.")
    return result


def load_json(path):
    def reject_nonfinite(value):
        raise ValueError(f"Nonfinite JSON value: {value}")

    try:
        with Path(path).open(encoding="utf-8") as stream:
            result = json.load(stream, parse_constant=reject_nonfinite)
    except (OSError, ValueError) as exc:
        raise BenchmarkError(f"Cannot read JSON report {path}: {exc}") from exc
    if not isinstance(result, dict):
        raise BenchmarkError(f"Expected a JSON object: {path}")
    return result


def preflight(binary, requested_device, timeout):
    with tempfile.TemporaryDirectory(prefix="gemtrace-gpu-preflight-") as temporary:
        path = Path(temporary) / "devices.json"
        try:
            completed = subprocess.run([str(binary), "devices", "--output", str(path)],
                                       capture_output=True, text=True, timeout=min(timeout, 30), check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BenchmarkError(f"Device preflight failed: {exc}") from exc
        if completed.returncode:
            detail = (completed.stdout + completed.stderr).strip()[-6000:]
            raise BenchmarkError(f"Device preflight returned {completed.returncode}. "
                                 f"Use the current HIP-enabled executable.\n{detail}")
        report = load_json(path)
    if not isinstance(report.get("version"), str) or not report["version"]:
        raise BenchmarkError("The device report does not identify the GemTrace version.")
    if report.get("hip_compiled") is not True:
        raise BenchmarkError("The executable reports HIP was not compiled. Build with `make hip`; no benchmark ran.")
    if report.get("cpu_available") is not True:
        raise BenchmarkError("The executable does not report an available CPU reference.")
    runtime_error = report.get("hip_runtime_error")
    if not isinstance(runtime_error, str) or runtime_error:
        raise BenchmarkError(f"HIP runtime preflight failed: {runtime_error!r}; no benchmark ran.")
    devices = report.get("devices")
    if not isinstance(devices, list) or not devices:
        raise BenchmarkError("No HIP GPU was reported. Check the driver/device permissions; no benchmark ran.")
    seen = set()
    for device in devices:
        if (not isinstance(device, dict) or type(device.get("id")) is not int or
                not 0 <= device["id"] <= 1023 or device["id"] in seen or
                any(not isinstance(device.get(key), str) or not device[key]
                    for key in ("name", "architecture", "pci_bus_id")) or
                type(device.get("integrated")) is not bool or
                type(device.get("memory_bytes")) is not int or device["memory_bytes"] <= 0):
            raise BenchmarkError("Malformed or duplicate GPU entry in the device report.")
        seen.add(device["id"])
    if requested_device == "auto":
        selected = max(devices, key=lambda device: (
            not device["integrated"], device["architecture"].startswith("gfx1201"), device["memory_bytes"]))
    else:
        selected = next((device for device in devices if device["id"] == int(requested_device)), None)
        if selected is None:
            raise BenchmarkError(f"Device {requested_device} is not in the actual HIP device report.")
    return report, selected


def integer_field(mapping, key):
    value = mapping.get(key)
    if type(value) is not int or value < 0:
        raise BenchmarkError(f"Metadata field {key!r} must be a nonnegative integer.")
    return value


def validate_metadata(metadata, backend, precision, selected, size, spp, seed, batch, version):
    render, compute, stats = (metadata.get(key) for key in ("render", "compute", "statistics"))
    if not all(isinstance(item, dict) for item in (render, compute, stats)):
        raise BenchmarkError("Render sidecar lacks render, compute or statistics metadata.")
    expected = {"width": size, "height": size, "spp": spp, "seed": seed,
                "max_depth": MAX_DEPTH, "backend": backend, "backend_requested": backend,
                "precision": precision, "precision_requested": precision,
                "gpu_batch_spp": batch, **SCENE_RENDER}
    for key, value in expected.items():
        if key not in render or render[key] != value:
            raise BenchmarkError(f"Render metadata mismatch for {key}: expected {value!r}, got {render.get(key)!r}.")
    for key in ("width", "height", "spp", "seed", "max_depth", "gpu_batch_spp"):
        integer_field(render, key)
    if compute.get("backend") != backend or compute.get("precision") != precision:
        raise BenchmarkError("The actual compute backend/precision does not match the benchmark case.")
    if metadata.get("version") != version or metadata.get("cut") != "round" or metadata.get("material") != "diamond":
        raise BenchmarkError("Render version or scene differs from the benchmark request.")
    display = metadata.get("display")
    if not isinstance(display, dict) or display.get("linear_pfm") is not True:
        raise BenchmarkError("The renderer did not report linear PFM output.")
    if any(not isinstance(metadata.get(key), dict)
           for key in ("geometry", "cut_parameters", "illumination", "observer")):
        raise BenchmarkError("The renderer omitted required scene metadata.")
    if metadata["cut_parameters"].get("diameter_mm") != 6.5:
        raise BenchmarkError("The renderer did not report the requested 6.5 mm diameter.")
    expected_device = selected["id"] if backend == "hip" else -1
    if type(compute.get("device_id")) is not int or compute["device_id"] != expected_device or render.get("device") != expected_device:
        raise BenchmarkError("Actual render device differs from the selected benchmark device.")
    if backend == "hip" and (compute.get("device_name") != selected["name"] or
                             compute.get("device_architecture") != selected["architecture"]):
        raise BenchmarkError("The HIP device identity changed after preflight.")
    seconds = stats.get("seconds")
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds <= 0:
        raise BenchmarkError("Renderer timing must be a finite positive number.")
    paths = integer_field(stats, "paths")
    for key in (*TERMINATIONS, "primary_hits", "surface_hits", "tir_events"):
        integer_field(stats, key)
    if paths != size * size * spp:
        raise BenchmarkError(f"Incorrect path count: expected {size * size * spp}, got {paths}.")
    if sum(stats[key] for key in TERMINATIONS) != paths:
        raise BenchmarkError("Path terminations do not add up to the path count.")
    if stats["medium_errors"]:
        raise BenchmarkError("A render reported medium-consistency errors.")
    if stats["primary_hits"] > paths:
        raise BenchmarkError("Primary-hit count exceeds the total path count.")
    threads = integer_field(render, "threads")
    if backend == "cpu" and threads < 1:
        raise BenchmarkError("The CPU renderer did not report a positive worker count.")
    return render, compute, stats


def scene_signature(metadata):
    return {key: metadata.get(key) for key in
            ("version", "cut", "material", "geometry", "cut_parameters", "illumination", "observer")}


def render_failure_message(message, log):
    """Include a bounded log tail without reading a potentially huge log."""
    detail = f"{message}; see {log}."
    try:
        with log.open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            skipped = max(0, stream.tell() - LOG_TAIL_BYTES)
            stream.seek(skipped)
            lines = stream.read(LOG_TAIL_BYTES).decode("utf-8", errors="replace").splitlines()
    except OSError as exc:
        return f"{detail}\nCould not read renderer log: {exc}"
    if skipped or len(lines) > LOG_TAIL_LINES:
        detail += "\n[Earlier log output omitted]"
    tail = "\n".join(lines[-LOG_TAIL_LINES:]).strip()
    return f"{detail}\nRenderer log tail:\n{tail or '(empty log)'}"


def render_case(args, selected, version, output, case, phase, repeat, seed, size, spp):
    name, backend, precision = case
    stem = f"{phase}-{repeat:02d}-{name}"
    png = output / f"{stem}.png"
    command = [str(args.binary), "render", "--backend", backend, "--precision", precision,
               "--device", str(selected["id"]) if backend == "hip" else "auto",
               "--gpu-batch-spp", str(args.gpu_batch_spp), "--width", str(size), "--height", str(size),
               "--spp", str(spp), "--threads", str(args.threads), "--seed", str(seed),
               "--max-depth", str(MAX_DEPTH), "--cut", "round", "--material", "diamond",
               "--diameter", "6.5", "--yaw", "25", "--elevation", "65", "--fov", "30",
               "--exposure", "0", "--mode", "beauty", "--light", "studio", "--background", "dark",
               "--illuminant", "d65", "--polarization", "on", "--analyzer", "none",
               "--absorption-scale", "1", "--dispersion-scale", "1", "--linear", "--output", str(png)]
    log = output / f"{stem}.log"
    print(f"{phase} {repeat}: {name}, {size}x{size}, {spp} spp, seed {seed}", flush=True)
    try:
        with log.open("x", encoding="utf-8") as stream:
            stream.write(shlex.join(command) + "\n\n")
            stream.flush()
            started = time.perf_counter()
            completed = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT,
                                       timeout=args.timeout, check=False)
            elapsed = time.perf_counter() - started
    except subprocess.TimeoutExpired as exc:
        raise BenchmarkError(render_failure_message(f"Render exceeded {args.timeout:g} seconds", log)) from exc
    except OSError as exc:
        raise BenchmarkError(f"Cannot execute render; see {log}: {exc}") from exc
    if completed.returncode:
        raise BenchmarkError(render_failure_message(f"{name} returned {completed.returncode}", log))
    sidecar, pfm_path = png.with_suffix(".json"), png.with_suffix(".pfm")
    metadata = load_json(sidecar)
    render, compute, stats = validate_metadata(metadata, backend, precision, selected,
                                               size, spp, seed, args.gpu_batch_spp, version)
    try:
        with png.open("rb") as stream:
            if stream.read(8) != b"\x89PNG\r\n\x1a\n":
                raise BenchmarkError(f"Missing or invalid PNG output: {png}")
    except OSError as exc:
        raise BenchmarkError(f"Cannot read PNG output {png}: {exc}") from exc
    image = read_pfm(pfm_path, expected_size=(size, size))
    row = {"phase": phase, "repeat": repeat, "case": name, "seed": seed,
           "width": size, "height": size, "spp": spp, "max_depth": MAX_DEPTH,
           "backend": compute["backend"], "precision": compute["precision"],
           "device_id": compute["device_id"], "device_name": compute.get("device_name", ""),
           "device_architecture": compute.get("device_architecture", ""),
           "pci_bus_id": selected["pci_bus_id"] if backend == "hip" else "",
           "threads": render["threads"], "gpu_batch_spp": args.gpu_batch_spp,
           "render_seconds": stats["seconds"], "subprocess_wall_seconds": elapsed,
           "paths": stats["paths"], "primary_hits": stats["primary_hits"],
           "surface_hits": stats["surface_hits"], "tir_events": stats["tir_events"],
           **{key: stats[key] for key in TERMINATIONS}, "pfm_min": image.minimum,
           "pfm_max": image.maximum, "mean_linear_Y": image.mean_y,
           "png": png.name, "pfm": pfm_path.name, "metadata": sidecar.name,
           "log": log.name, "command": command}
    print(f"  actual {row['backend']}/{row['precision']}: {row['render_seconds']:.6f} s render, "
          f"{elapsed:.6f} s process; depth terminations={row['depth_terminated']}", flush=True)
    return row, metadata


def describe(values):
    values = list(values)
    return {"count": len(values), "median": statistics.median(values),
            "min": min(values), "max": max(values), "range": max(values) - min(values)}


def summarize_runs(rows):
    summary = {}
    for name, _, _ in CASES:
        case_rows = [row for row in rows if row["case"] == name]
        summary[name] = {"render_seconds": describe(row["render_seconds"] for row in case_rows),
                         "subprocess_wall_seconds": describe(row["subprocess_wall_seconds"] for row in case_rows),
                         "depth_terminated": describe(row["depth_terminated"] for row in case_rows)}
    cpu = summary["cpu-double"]
    for name in ("hip-double", "hip-float"):
        entry = summary[name]
        entry["render_speedup_ratio_of_medians"] = cpu["render_seconds"]["median"] / entry["render_seconds"]["median"]
        entry["wall_speedup_ratio_of_medians"] = cpu["subprocess_wall_seconds"]["median"] / entry["subprocess_wall_seconds"]["median"]
        for key in ("render_speedup_vs_cpu_double", "wall_speedup_vs_cpu_double",
                    "relative_rms_vs_cpu_double", "mean_Y_difference_vs_cpu_double",
                    "relative_mean_Y_difference_vs_cpu_double", "max_abs_vs_cpu_double"):
            values = [row[key] for row in rows if row["case"] == name and row.get(key) is not None]
            entry[key] = describe(values) if values else None
    return summary


def write_reports(output, report):
    temporary = output / "summary.json.tmp"
    temporary.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(output / "summary.json")
    with (output / "runs.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows([*report["warmups"], *report["runs"]])


def system_info(binary):
    digest = hashlib.sha256()
    with binary.open("rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    cpu_model = ""
    try:
        with Path("/proc/cpuinfo").open() as stream:
            for line in stream:
                if line.startswith("model name"):
                    cpu_model = line.partition(":")[2].strip()
                    break
    except OSError:
        pass
    return {"platform": platform.platform(), "python": platform.python_version(),
            "cpu_model": cpu_model or platform.processor(), "logical_cpus": os.cpu_count(),
            "binary": str(binary), "binary_sha256": digest.hexdigest(),
            "gpu_environment": {key: os.environ[key] for key in
                ("HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES", "CUDA_VISIBLE_DEVICES", "GPU_DEVICE_ORDINAL")
                if key in os.environ}}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--binary", type=Path, default=SOURCE / "build-hip/gemtrace")
    parser.add_argument("--size", type=int, default=256, help="Square image side (default: 256)")
    parser.add_argument("--spp", type=int, default=256, help="Wavelength paths per pixel (default: 256)")
    parser.add_argument("--repeats", type=int, default=3, help="Matched-seed measured repetitions (default: 3)")
    parser.add_argument("--threads", type=int, default=0, help="CPU threads; 0 uses renderer automatic selection")
    parser.add_argument("--seed", type=int, default=42, help="First seed; repeat i uses seed + i (default: 42)")
    parser.add_argument("--device", default="auto", help="HIP device index or auto (default: auto)")
    parser.add_argument("--gpu-batch-spp", type=int, default=64, help="HIP sample batch, a multiple of 8 (default: 64)")
    parser.add_argument("--timeout", type=float, default=3600, help="Seconds allowed per render (default: 3600)")
    parser.add_argument("--output", type=Path, help="New or empty results directory (default: renders/gpu-benchmark-TIMESTAMP)")
    args = parser.parse_args(argv)
    for name, value, lower, upper in (("size", args.size, 1, 8192), ("spp", args.spp, 1, 1048576),
                                    ("repeats", args.repeats, 1, 100), ("threads", args.threads, 0, 1024)):
        if not lower <= value <= upper:
            parser.error(f"--{name} must be between {lower} and {upper}")
    if not 0 <= args.seed <= (1 << 64) - args.repeats:
        parser.error("--seed and repeat seeds must fit an unsigned 64-bit integer")
    if args.device != "auto" and (len(args.device) > 4 or not args.device.isascii() or
                                  not args.device.isdigit() or not 0 <= int(args.device) <= 1023):
        parser.error("--device must be auto or an integer from 0 to 1023")
    if not 8 <= args.gpu_batch_spp <= 4096 or args.gpu_batch_spp % 8:
        parser.error("--gpu-batch-spp must be a multiple of 8 between 8 and 4096")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("--timeout must be finite and positive")
    args.binary = args.binary.expanduser().resolve()
    if not args.binary.is_file() or not os.access(args.binary, os.X_OK):
        parser.error(f"GemTrace executable not found or not executable: {args.binary}")
    if args.output is not None:
        args.output = args.output.expanduser().resolve()
    return args


def main(argv=None):
    args = parse_args(argv)
    output = None
    report = None
    try:
        device_report, selected = preflight(args.binary, args.device, args.timeout)
        print(f"Verified HIP device {selected['id']}: {selected['name']} "
              f"({selected['architecture']}, PCI {selected['pci_bus_id']})", flush=True)
        print("The separate `make gpu-check` validation is not run by this benchmark.", flush=True)
        stamp = datetime.now(timezone.utc)
        output = args.output or SOURCE / "renders" / f"gpu-benchmark-{stamp:%Y%m%dT%H%M%S-%fZ}"
        if output.exists() and (not output.is_dir() or any(output.iterdir())):
            raise BenchmarkError(f"Results directory must be new or empty: {output}")
        output.mkdir(parents=True, exist_ok=True)
        report = {"schema_version": 1, "status": "running", "created_utc": stamp.isoformat(),
                  "system": system_info(args.binary), "device_report": device_report,
                  "selected_device": selected, "settings": {
                      "width": args.size, "height": args.size, "spp": args.spp, "repeats": args.repeats,
                      "threads_requested": args.threads, "first_seed": args.seed, "max_depth": MAX_DEPTH,
                      "gpu_batch_spp": args.gpu_batch_spp, "device_requested": args.device,
                      "cut": "round", "material": "diamond", "diameter_mm": 6.5, **SCENE_RENDER},
                  "warmup_settings": {"width": 32, "height": 32, "spp": 16},
                  "warmups": [], "runs": [], "comparisons": [],
                  "metric_notes": [
                      "Only successful, metadata-validated actual HIP runs produce GPU timings.",
                      "Renderer time is statistics.seconds; subprocess wall time includes startup and output writing.",
                      "Python validation and image analysis are outside subprocess timing.",
                      "Warmups are excluded; each invocation remains a fresh process.",
                      "PFM is unclipped linear RGB serialized as float32, including for internal double precision.",
                      "Image differences are descriptive Monte Carlo observations, not accuracy proofs or confidence bounds.",
                      "Null relative differences mean their reference normalization was zero.",
                      "Depth terminations are recorded and are not included in medium_errors."]}
        write_reports(output, report)
        for case in CASES:
            row, _ = render_case(args, selected, device_report.get("version"), output, case,
                                 "warmup", 0, args.seed, 32, 16)
            report["warmups"].append(row)
            write_reports(output, report)
        for index in range(args.repeats):
            seed = args.seed + index
            # Rotate order to reduce a fixed ordering bias from clock/temperature drift.
            order = CASES[index % len(CASES):] + CASES[:index % len(CASES)]
            matched = {}
            for case in order:
                row, metadata = render_case(args, selected, device_report.get("version"), output,
                                            case, "measured", index + 1, seed, args.size, args.spp)
                matched[case[0]] = (row, metadata)
                report["runs"].append(row)
                write_reports(output, report)
            cpu_row, cpu_metadata = matched["cpu-double"]
            reference = read_pfm(output / cpu_row["pfm"], (args.size, args.size))
            for name in ("hip-double", "hip-float"):
                row, metadata = matched[name]
                if scene_signature(metadata) != scene_signature(cpu_metadata):
                    raise BenchmarkError("Matched render scene metadata differs between CPU and HIP.")
                candidate = read_pfm(output / row["pfm"], (args.size, args.size))
                metrics = compare_images(reference, candidate)
                row.update(relative_rms_vs_cpu_double=metrics["relative_rms"],
                           mean_Y_difference_vs_cpu_double=metrics["mean_Y_difference"],
                           relative_mean_Y_difference_vs_cpu_double=metrics["relative_mean_Y_difference"],
                           max_abs_vs_cpu_double=metrics["max_abs"],
                           render_speedup_vs_cpu_double=cpu_row["render_seconds"] / row["render_seconds"],
                           wall_speedup_vs_cpu_double=cpu_row["subprocess_wall_seconds"] / row["subprocess_wall_seconds"])
                report["comparisons"].append({"repeat": index + 1, "seed": seed, "case": name, **metrics})
            write_reports(output, report)
        report["summary"] = summarize_runs(report["runs"])
        report["status"] = "complete"
        report["finished_utc"] = datetime.now(timezone.utc).isoformat()
        write_reports(output, report)
        print("\nMeasured medians (warmups excluded):", flush=True)
        for name, entry in report["summary"].items():
            timing = entry["render_seconds"]
            speedup = entry.get("render_speedup_ratio_of_medians")
            suffix = f"; measured CPU/HIP ratio {speedup:.3f}x" if speedup is not None else ""
            print(f"  {name}: {timing['median']:.6f} s "
                  f"[min {timing['min']:.6f}, max {timing['max']:.6f}]{suffix}")
        print(f"Results: {output}\nReports: summary.json and runs.csv", flush=True)
        return 0
    except (BenchmarkError, OSError, ValueError, OverflowError, KeyboardInterrupt) as exc:
        interrupted = isinstance(exc, KeyboardInterrupt)
        error = "Interrupted by user" if interrupted else str(exc)
        if report is not None and output is not None:
            report["status"] = "interrupted" if interrupted else "failed"
            report.pop("summary", None)
            report["error"] = error
            report["finished_utc"] = datetime.now(timezone.utc).isoformat()
            try:
                write_reports(output, report)
            except (OSError, ValueError) as write_error:
                print(f"Could not update reports: {write_error}", file=sys.stderr)
        print(f"Benchmark stopped: {error}", file=sys.stderr)
        if report is not None:
            print(f"Partial outputs retained at {output}; this is not a completed benchmark.", file=sys.stderr)
        return 130 if interrupted else 1


if __name__ == "__main__":
    raise SystemExit(main())
