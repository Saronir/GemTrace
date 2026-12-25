#!/usr/bin/env python3
"""Local browser controls for the GemTrace C++ renderer (Python standard library)."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import webbrowser


ROOT = Path(__file__).resolve().parents[1]
HTML = Path(__file__).with_name("viewer.html")
VERSION = "0.5.0"
ENUMS = {
    "cut": ["round", "old-european", "emerald", "cushion", "radiant",
            "oval", "pear", "marquise", "asscher", "baguette", "trillion"],
    "material": ["diamond", "yellow-diamond", "blue-diamond", "sapphire", "ruby",
                 "pink-spinel", "grey-spinel", "clear-spinel", "fused-silica",
                 "quartz", "amethyst", "citrine", "smoky-quartz", "calcite",
                 "moissanite", "emerald", "aquamarine", "peridot", "garnet", "zircon"],
    "light": ["soft-window", "light-tent", "stripboxes", "dark-field", "studio", "daylight", "warm", "office", "uniform"],
    "mode": ["beauty", "normals", "pathlength", "leakage", "dolp", "docp"],
    "background": ["dark", "light"],
    "polarization": ["on", "off"],
    "analyzer": ["none", "0", "45", "90", "135"],
    "source-polarizer": ["none", "0", "45", "90", "135"],
    "birefringence": ["off", "uniaxial"],
    "illuminant": ["auto", "d65", "d50", "a", "e", "blackbody", "office"],
    "backend": ["auto", "cpu", "hip"],
    "precision": ["auto", "double", "float"],
}
DEFAULTS = {
    "cut": "round", "material": "diamond", "light": "soft-window", "mode": "beauty",
    "background": "light", "width": 768, "height": 768, "spp": 512,
    "light-rotation": 0.0, "light-size": 1.0, "light-fill": 1.0, "light-softness": "auto",
    "threads": min(os.cpu_count() or 1, 16), "yaw": 25.0, "elevation": 65.0,
    "exposure": 0.0, "seed": 42, "diameter": 6.5, "ratio": 1.0,
    "table": 0.58, "crown": 34.5, "pavilion": 40.75, "girdle": 0.03,
    "culet": 0.015, "corner": 0.22, "absorption-scale": 1.0, "dispersion-scale": 1.0,
    "max-depth": 96, "polarization": "on", "analyzer": "none",
    "source-polarizer": "none", "birefringence": "off",
    "optic-axis-yaw": 0.0, "optic-axis-elevation": 90.0,
    "illuminant": "auto", "temperature": 6500.0,
    "backend": "auto", "precision": "auto", "device": "auto", "gpu-batch-spp": 64,
}
# Mirror default_cut_parameters() in geometry.cpp. The API and cut menu share
# this map; explicit request values still override the selected cut's defaults.
_CUT_BASE = {"ratio": 1.35, "table": 0.58, "crown": 34.5, "pavilion": 40.75,
             "girdle": 0.03, "culet": 0.015, "corner": 0.22}
CUT_DEFAULTS = {
    "round": {**_CUT_BASE, "ratio": 1.0},
    "old-european": {**_CUT_BASE, "ratio": 1.0, "table": 0.43, "crown": 40.0,
                     "pavilion": 41.0, "culet": 0.07},
    "emerald": {**_CUT_BASE, "table": 0.64, "crown": 32.0, "pavilion": 43.0},
    "cushion": {**_CUT_BASE, "table": 0.55},
    "radiant": {**_CUT_BASE, "table": 0.62},
    "oval": {**_CUT_BASE, "ratio": 1.45},
    "pear": {**_CUT_BASE, "ratio": 1.50},
    "marquise": {**_CUT_BASE, "ratio": 1.80},
    "asscher": {**_CUT_BASE, "ratio": 1.0, "table": 0.64, "crown": 32.0,
                "pavilion": 43.0, "corner": 0.30},
    "baguette": {**_CUT_BASE, "ratio": 2.0, "table": 0.64, "crown": 32.0, "pavilion": 43.0},
    "trillion": {**_CUT_BASE, "ratio": 0.90, "corner": 0.10},
}
UNIAXIAL_MATERIALS = ("sapphire", "ruby", "quartz", "amethyst", "citrine", "smoky-quartz",
                      "calcite", "moissanite", "emerald", "aquamarine", "zircon")
# These settings belong to the viewer and must never become renderer flags.
PREVIEW_SAMPLES = (24, 64, 128, 256)
VIEWER_DEFAULTS = {"preview-spp": 64}
# Per-control safety bounds also make accidental unbounded requests impossible.
RANGES = {
    "width": (128, 1536, int), "height": (128, 1536, int), "spp": (1, 4096, int),
    "threads": (1, 128, int), "yaw": (-3600, 3600, float),
    "elevation": (-89, 89, float), "exposure": (-8, 8, float),
    "seed": (0, 2**32 - 1, int), "diameter": (0.5, 50, float),
    "ratio": (0.6, 3.0, float), "table": (0.2, 0.85, float),
    "crown": (15, 55, float), "pavilion": (25, 60, float),
    "girdle": (0.005, 0.12, float), "culet": (0, 0.2, float), "corner": (0.02, 0.45, float),
    "absorption-scale": (0, 10, float), "dispersion-scale": (0, 2, float),
    "max-depth": (8, 256, int),
    "temperature": (500, 100000, float),
    "gpu-batch-spp": (8, 4096, int),
    "light-rotation": (-3600, 3600, float), "light-size": (0.25, 4, float),
    "light-fill": (0, 4, float), "light-softness": (0, 1, float),
    "optic-axis-yaw": (-3600, 3600, float), "optic-axis-elevation": (-90, 90, float),
}


def validate_request(data):
    if not isinstance(data, dict):
        raise ValueError("Render request must be a JSON object.")
    phase = data.get("phase", "preview")
    if phase not in ("preview", "final"):
        raise ValueError("Phase must be preview or final.")
    params = dict(DEFAULTS)
    supplied = data.get("parameters", {})
    if not isinstance(supplied, dict):
        raise ValueError("Parameters must be a JSON object.")
    unknown = set(supplied) - set(DEFAULTS) - set(VIEWER_DEFAULTS)
    if unknown:
        raise ValueError("Unknown parameter: " + sorted(unknown)[0])
    selected_cut = supplied.get("cut", DEFAULTS["cut"])
    if isinstance(selected_cut, str) and selected_cut in CUT_DEFAULTS:
        params.update(CUT_DEFAULTS[selected_cut])
    preview_spp = supplied.get("preview-spp", VIEWER_DEFAULTS["preview-spp"])
    if isinstance(preview_spp, bool) or not isinstance(preview_spp, (int, float)) or preview_spp not in PREVIEW_SAMPLES:
        raise ValueError("Preview samples must be 24, 64, 128 or 256.")
    for key, value in supplied.items():
        if key in VIEWER_DEFAULTS:
            continue
        if key == "light-softness" and value == "auto":
            params[key] = "auto"
        elif key == "device":
            if value == "auto":
                params[key] = value
            elif not isinstance(value, bool) and isinstance(value, (int, str)) and re.fullmatch(r"[0-9]{1,4}", str(value)) and 0 <= int(value) <= 1023:
                params[key] = str(int(value))
            else:
                raise ValueError("Device must be auto or an integer from 0 to 1023.")
        elif key in ENUMS:
            if not isinstance(value, str) or value not in ENUMS[key]:
                raise ValueError(f"Invalid {key}.")
            params[key] = value
        else:
            low, high, kind = RANGES[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{key} must be a number.")
            if not math.isfinite(value) or not low <= value <= high:
                raise ValueError(f"{key} must be between {low} and {high}.")
            if kind is int and int(value) != value:
                raise ValueError(f"{key} must be an integer.")
            params[key] = kind(value)
    if params["backend"] == "cpu" and params["precision"] == "float":
        raise ValueError("The CPU reference renderer uses double precision.")
    if params["backend"] == "cpu" and params["device"] != "auto":
        raise ValueError("Select automatic device selection when using the CPU renderer.")
    if params["gpu-batch-spp"] % 8:
        raise ValueError("GPU batch size must be a multiple of 8.")
    if params["polarization"] == "off" and (params["analyzer"] != "none" or
            params["source-polarizer"] != "none" or params["mode"] in ("dolp", "docp")):
        raise ValueError("Enable polarization for a source polarizer, analyzer or polarization diagnostic.")
    if params["analyzer"] != "none" and params["mode"] != "beauty":
        raise ValueError("The camera analyzer applies to beauty renders; diagnostics show light before the analyzer.")
    if params["birefringence"] == "uniaxial":
        if params["material"] not in UNIAXIAL_MATERIALS:
            raise ValueError("This material has no supported uniaxial model; choose a supported crystal or turn birefringence off.")
        if params["backend"] not in ("auto", "cpu") or params["precision"] not in ("auto", "double") or params["device"] != "auto":
            raise ValueError("Experimental uniaxial transport requires CPU double precision and automatic device selection.")
        if params["polarization"] != "on" or params["mode"] != "beauty":
            raise ValueError("Experimental uniaxial transport requires polarized transport and the beauty view.")
    if phase == "preview":
        aspect = params["width"] / params["height"]
        params["width"] = 320 if aspect >= 1 else max(128, round(320 * aspect))
        params["height"] = 320 if aspect <= 1 else max(128, round(320 / aspect))
        params["spp"] = int(preview_spp)
    return phase, params


def render_command(binary, parameters, output):
    """Build only renderer arguments, after request validation strips viewer controls."""
    unknown = set(parameters) - set(DEFAULTS)
    if unknown:
        raise ValueError("Not a renderer parameter: " + sorted(unknown)[0])
    command = [str(binary), "render"]
    for key, value in parameters.items():
        command += ["--" + key, str(value)]
    return command + ["--output", str(output)]


def terminate_process(process):
    if process is None or process.poll() is not None:
        return
    try:
        process.terminate()
        process.wait(timeout=1.0)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=2.0)
    except (ProcessLookupError, OSError):
        pass


class RenderManager:
    def __init__(self, binary: Path, directory: Path):
        self.binary = binary
        self.directory = directory
        self.lock = threading.Lock()
        self.process = None
        self.job = 0
        self.image = None
        self.metadata = None
        self.state = {"id": 0, "state": "idle", "phase": "preview", "progress": 0,
                      "message": "Ready", "elapsed": 0, "image_id": 0}

    def start(self, phase, parameters):
        with self.lock:
            self.job += 1
            job = self.job
            previous = self.process
            self.process = None
            self.state = {
                "id": job, "state": "rendering", "phase": phase,
                "progress": 0, "message": "Starting renderer", "started": time.monotonic(),
                "image_id": self.state.get("image_id", 0), "parameters": parameters,
            }
        thread = threading.Thread(target=self._run, args=(job, phase, parameters, previous), daemon=True)
        thread.start()
        return job

    def _run(self, job, phase, parameters, previous):
        terminate_process(previous)
        output = self.directory / f"render-{job}.png"
        process = None
        try:
            command = render_command(self.binary, parameters, output)
            with self.lock:
                if job != self.job:
                    return
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                           text=True, errors="replace", bufsize=1, cwd=ROOT)
                self.process = process
                self.state["message"] = "Tracing spectral rays"
            lines = []
            for line in process.stdout:
                lines.append(line.rstrip())
                lines = lines[-40:]
                match = re.search(r"progress\s*[=:]\s*([\d.]+)", line, re.IGNORECASE)
                with self.lock:
                    if job != self.job:
                        break
                    if match:
                        self.state["progress"] = max(0, min(99, float(match.group(1))))
            return_code = process.wait()
            with self.lock:
                if job != self.job:
                    return
                self.process = None
                self.state["elapsed"] = time.monotonic() - self.state["started"]
                if return_code != 0 or not output.is_file():
                    self.state.update(state="error", message="Render failed", log="\n".join(lines)[-4000:])
                    return
                # Keep one display image and its data file. Files from cancelled jobs are cleaned below.
                self.image = output
                self.metadata = output.with_suffix(".json")
                self.state.update(state="ready", progress=100, image_id=job,
                                  message="Preview ready" if phase == "preview" else "Final render ready")
                if self.metadata.is_file():
                    try:
                        self.state["stats"] = json.loads(self.metadata.read_text(encoding="utf-8"))
                    except (OSError, json.JSONDecodeError):
                        pass
            self._clean_old_files(job)
        except Exception as exc:
            with self.lock:
                if job == self.job:
                    self.process = None
                    self.state.update(state="error", message=str(exc),
                                      elapsed=time.monotonic() - self.state["started"])
        finally:
            if process is not None:
                terminate_process(process)
                if process.stdout:
                    process.stdout.close()

    def _clean_old_files(self, finished_job):
        # A newer job may already be writing. Only remove strictly older outputs.
        for path in self.directory.glob("render-*"):
            match = re.match(r"render-(\d+)\.", path.name)
            if match and int(match.group(1)) < finished_job:
                try:
                    path.unlink()
                except OSError:
                    pass

    def snapshot(self):
        with self.lock:
            result = dict(self.state)
            if result["state"] == "rendering":
                result["elapsed"] = time.monotonic() - result["started"]
            result.pop("started", None)
            return result

    def bytes_for(self, metadata=False):
        with self.lock:
            path = self.metadata if metadata else self.image
            if path and path.is_file():
                return path.read_bytes()
        return None

    def cancel(self):
        with self.lock:
            self.job += 1
            process, self.process = self.process, None
            self.state.update(id=self.job, state="cancelled", message="Render stopped")
            if "started" in self.state:
                self.state["elapsed"] = time.monotonic() - self.state["started"]
        threading.Thread(target=terminate_process, args=(process,), daemon=True).start()

    def close(self):
        with self.lock:
            self.job += 1
            process, self.process = self.process, None
        terminate_process(process)


class ViewerServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Status polling should not flood a user's terminal.
        if args and str(args[0]).startswith("POST"):
            sys.stdout.write("viewer: " + format % args + "\n")

    def _send(self, status, body, content_type="application/json; charset=utf-8", attachment=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if attachment:
            self.send_header("Content-Disposition", 'attachment; filename="' + attachment + '"')
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status, value):
        self._send(status, json.dumps(value, allow_nan=False).encode("utf-8"))

    def _local_request(self):
        host = self.headers.get("Host", "")
        port = self.server.server_port
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def do_GET(self):
        if not self._local_request():
            self._json(403, {"error": "Use the local viewer address."})
            return
        path = urlsplit(self.path).path
        if path == "/":
            document = HTML.read_text(encoding="utf-8").replace("__GEMTRACE_TOKEN__", self.server.token)
            self._send(200, document.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/config":
            self._json(200, {"version": VERSION, "defaults": {**DEFAULTS, **VIEWER_DEFAULTS},
                             "options": {**ENUMS, "preview-spp": PREVIEW_SAMPLES},
                             "cut_defaults": CUT_DEFAULTS, "uniaxial_materials": UNIAXIAL_MATERIALS,
                             "compute": self.server.capabilities})
        elif path == "/api/status":
            self._json(200, self.server.manager.snapshot())
        elif path in ("/image.png", "/download.png", "/metadata.json"):
            metadata = path == "/metadata.json"
            content = self.server.manager.bytes_for(metadata)
            if content is None:
                self._json(404, {"error": "No completed render yet."})
            else:
                extension = ".json" if metadata else ".png"
                attachment = "GemTrace-render" + extension if path != "/image.png" else None
                self._send(200, content, "application/json" if metadata else "image/png", attachment)
        else:
            self._json(404, {"error": "Not found."})

    def do_POST(self):
        if not self._local_request() or self.headers.get("X-GemTrace-Token") != self.server.token:
            self._json(403, {"error": "Refresh the local viewer and try again."})
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            self._json(415, {"error": "Expected JSON."})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 16384:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(size))
            path = urlsplit(self.path).path
            if path == "/api/render":
                phase, parameters = validate_request(data)
                job = self.server.manager.start(phase, parameters)
                self._json(202, {"id": job, "phase": phase})
            elif path == "/api/cancel":
                self.server.manager.cancel()
                self._json(200, {"state": "cancelled"})
            else:
                self._json(404, {"error": "Not found."})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})


def find_binary(requested):
    if requested:
        candidate = Path(requested).expanduser().resolve()
        if not candidate.is_file():
            raise ValueError(f"Renderer not found: {candidate}")
        return candidate
    candidates = [ROOT / "build-hip" / "gemtrace", ROOT / "build" / "gemtrace", ROOT / "build" / "gemtrace.exe",
                  ROOT / "build" / "Release" / "gemtrace.exe", ROOT / "gemtrace"]
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    raise ValueError("Build GemTrace first, or pass --binary /path/to/gemtrace.")


def read_capabilities(binary):
    """Read the renderer's own discovery report; never infer a GPU from its name."""
    fallback = {"cpu_available": True, "hip_compiled": False, "devices": [],
                "hip_runtime_error": ""}
    try:
        with tempfile.TemporaryDirectory(prefix="gemtrace-devices-") as directory:
            output = Path(directory) / "devices.json"
            result = subprocess.run([str(binary), "devices", "--output", str(output)],
                                    cwd=ROOT, text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, timeout=10, check=False)
            if result.returncode:
                raise ValueError((result.stderr or result.stdout).strip()[-1000:] or "Device discovery failed.")
            report = json.loads(output.read_text(encoding="utf-8"))
            if not isinstance(report, dict) or not isinstance(report.get("devices"), list):
                raise ValueError("Invalid device discovery report.")
            return report
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        fallback["hip_runtime_error"] = str(exc)
        return fallback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", help="Path to the compiled GemTrace executable")
    parser.add_argument("--port", type=int, default=8765, help="Local HTTP port (default: 8765; 0 chooses a free port)")
    parser.add_argument("--no-browser", action="store_true", help="Print the URL without opening a browser")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("Port must be between 0 and 65535.")
    try:
        binary = find_binary(args.binary)
    except ValueError as exc:
        parser.error(str(exc))
    with tempfile.TemporaryDirectory(prefix="gemtrace-viewer-") as directory:
        manager = RenderManager(binary, Path(directory))
        try:
            server = ViewerServer(("127.0.0.1", args.port), Handler)
        except OSError as exc:
            parser.error(f"Could not start viewer: {exc}; try another --port.")
        server.manager = manager
        server.token = secrets.token_urlsafe(24)
        server.capabilities = read_capabilities(binary)
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"GemTrace {VERSION} viewer: {url}\nRenderer: {binary}\nPress Ctrl+C to stop.", flush=True)
        if not args.no_browser:
            threading.Timer(0.3, lambda: webbrowser.open(url)).start()
        try:
            server.serve_forever(poll_interval=0.25)
        except KeyboardInterrupt:
            print("\nStopping viewer.")
        finally:
            manager.close()
            server.server_close()


if __name__ == "__main__":
    main()
