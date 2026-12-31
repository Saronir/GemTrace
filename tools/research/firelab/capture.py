"""One process per paired arc. Persist the exact native report and untonemapped XYZ."""

import base64
import csv
import io
import gzip
import json
import math
import os
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from ..engine import VERSION, atomic, check, digest, summarize
from .protocol import encode, plan


def csv_text(rows):
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    for row in rows:
        w.writerow(
            {
                k: encode(v) if isinstance(v, (list, tuple, dict)) else v
                for k, v in row.items()
            }
        )
    return out.getvalue()


def launch(binary, flags, *, preview=False):
    with tempfile.TemporaryDirectory(prefix="gt-fire-") as folder:
        out = Path(folder) / "arc.json"
        cmd = [
            str(binary),
            "analyze",
            *[s for k, v in flags.items() for s in ("--" + k, str(v))],
            "--output",
            str(out),
        ]
        start = time.monotonic()
        proc = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            timeout=180 if preview else 86400,
        )
        if proc.returncode:
            raise ValueError((proc.stderr or proc.stdout)[-1000:] + " " + encode(flags))
        obj = {
            "flags": flags,
            "report": json.loads(out.read_bytes()),
            "seconds": time.monotonic() - start,
            "linear": (out.parent / "arc-signals.csv").read_text(),
        }
        if preview:
            obj["png"] = base64.b64encode(
                (out.parent / "arc-pane-1.png").read_bytes()
            ).decode()
        return obj


def validate(x, d):
    r = d["render"]
    m = d["performance"]
    frames = m["rocking"]["panes"]
    check(
        d["version"] == VERSION
        and d["geometry"]["watertight"]
        and d["geometry"]["convex"]
        and x["cut"] == d["cut"]
        and d["material"] == "diamond",
        "Study binary or geometry mismatch",
    )
    tilt = x["tilt"]
    check(
        [p["tilt"] for p in frames] == [-tilt, 0, tilt]
        and all(p["light"] == x["light"] for p in frames),
        "Unexpected lighting or camera poses",
    )
    check(
        all(
            r[k] == x[k]
            for k in (
                "seed",
                "width",
                "spp",
                "light",
                "precision",
                "backend",
                "yaw",
                "threads",
            )
        )
        and r["height"] == r["width"]
        and r["polarization"] == "on"
        and r["dispersion_scale"] == 1
        and r["observer_deg"] == x["observer"]
        and r["observer_opacity"] == x["observer-opacity"]
        and r["light_rotation_deg"] == 0
        and r["max_depth"] == 1024,
        "Camera mismatch",
    )
    check(
        all(
            x[k] == r[k.replace("-", "_")]
            for k in (
                "wavelength-seed",
                "packet-size",
                "pixel-sampler",
                "wave-sampler",
                "box-power",
            )
        ),
        "Sampling design mismatch",
    )
    check(
        all(
            x.get(k, default) == r[k.replace("-", "_")]
            for k, default in (
                ("box-width", 1),
                ("box-height", 1),
                ("box-balance", 1),
                ("light-fill", 1),
                ("light-softness", "auto"),
            )
        ),
        "Panel configuration mismatch",
    )
    if x["light"] in ("studio","soft-window","stripboxes"):
        check(math.isfinite(r["panel_integral"]) and r["panel_integral"] > 0,
              "Invalid source integral")
    else:
        check(r["box_power"]=="native" and "panel_integral" not in r,
              "Unexpected panel in native environment")
    for k, q in zip(
        ("table", "crown", "pavilion", "culet", "lower-half", "girdle"),
        (
            "table_ratio",
            "crown_angle_deg",
            "pavilion_angle_deg",
            "culet_ratio",
            "lower_half_ratio",
            "girdle_ratio",
        ),
    ):
        check(
            abs(x[k] - d["cut_parameters"][q]) < 1e-11, "Unexpected cut dimension " + k
        )
    check(
        m["paths"] == 6 * r["width"] ** 2 * r["spp"]
        and not m["depth_terminated"]
        and not d["statistics"]["medium_errors"],
        "Path count, depth or boundary failure",
    )
    check(
        abs(
            sum(m[k] for k in ("return", "leakage", "glare", "absorbed", "residual"))
            - 1
        )
        < 1e-9,
        "Directional balance failure",
    )
    check(
        all(math.isfinite(p["fire"]) and p["fire"] >= 0 for p in frames), "Invalid fire"
    )
    if "detector-fwhm" in x:
        expected_pitch = math.degrees(2 * math.atan(math.tan(math.radians(x["fov"]/2))/r["height"])) * 60
        check(
            d["detector"]["fwhm_arcmin"] == x["detector-fwhm"]
            and math.isclose(d["detector"]["pitch_arcmin"], expected_pitch, rel_tol=1e-12)
            and r["fov"] == x["fov"], "Detector mismatch"
        )
    return frames


def reduce_record(rec):
    from ..estimators import Arc, decode

    x, d = rec["flags"], rec["report"]
    frames = validate(x, d)
    labels, img = decode(rec["linear"])
    arc = Arc(labels, x["width"])
    v, panes = arc.evaluate(img, frames)
    err = max(abs(a["fire"] - b["fire"]) for a, b in zip(panes, frames))
    if x.get("optics") == "on":
        row = summarize(d, x)
        check(abs(row["fire"] - v["fire"]) < 2e-12, "Wrong angular aggregation")
        v.update(row)
    r = d["render"]
    m = d["performance"]
    check(m["probe_grid"] == x["probe-grid"], "Unexpected directional grid")
    check(m["worst_window"] == max(p["window"] for p in frames + m["tilt_sweep"]),
          "Window sweep mismatch")
    diagnostic = {}
    if "roulette" in x or "influence" in x:
        check(r["roulette"] == x.get("roulette", "standard") and
              r["influence"] == (x.get("influence", "off") == "on"),
              "Transport configuration mismatch")
        diagnostic["transport"] = {k: m[k] for k in (
            "surface_hits", "tir_events", "roulette_terminated", "render_seconds")}
    return {
        **diagnostic,
        "directional": {"window": m["worst_window"], "return": m["return"]},
        "metrics": v,
        "seconds": rec["seconds"],
        "xyz": img,
        "arc": arc,
        "mask": digest(labels.astype("<i8").tobytes()),
        "paths": d["performance"]["paths"],
        "reconstruction": err,
        "power": r.get("panel_integral"),
        "panels": r.get("panels", []),
        "panes": frames,
    }


class Pause(Exception):
    pass


class Store:
    def __init__(self, root, manifest, binary, jobs, hours, verify=False, *, budget=None):
        self.root, self.manifest, self.binary, self.verify = (
            root,
            manifest,
            binary,
            verify,
        )
        self.jobs = jobs
        self.pool = ThreadPoolExecutor(max_workers=jobs)
        self.limit = time.monotonic() + hours * 3600 if hours else math.inf
        self.start = time.monotonic()
        self.index = {}
        self.masks = {}
        self.powers = {}
        self.total = plan(manifest) if budget is None else budget
        self.fresh = self.new_paths = 0
        self.phase = "starting"
        self.last = -math.inf

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.pool.shutdown(wait=True, cancel_futures=True)

    def progress(self, force=False):
        if self.verify or (not force and time.monotonic() - self.last < 12):
            return
        self.last = time.monotonic()
        elapsed = self.last - self.start
        n = sum(x["paths"] for x in self.index.values())
        info = {
            "phase": self.phase,
            "arcs": len(self.index),
            "upper": self.total["arcs"],
            "new": self.fresh,
            "paths": n,
            "path_upper": self.total["paths"],
            "seconds": elapsed,
            "new_paths": self.new_paths,
        }
        atomic(self.root / "progress.json", encode(info))
        print(
            f"{self.phase} | {len(self.index):,} / ≤{info['upper']:,} arcs | {n:,} paths | "
            f"{self.fresh:,} new in {elapsed:.1f}s",
            flush=True,
        )

    def key(self, x):
        return digest(encode([self.manifest["binary"], x]).encode())

    def read_or_run(self, x, key):
        path = self.root / "raw" / key[:2] / (key + ".json.gz")
        new = not path.exists()
        if new:
            check(not self.verify, "Missing capture " + key)
            rec = launch(self.binary, x)
            value = reduce_record(rec)
            rec["sha256"] = digest(encode(rec).encode())
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".part")
            tmp.write_bytes(
                gzip.compress(encode(rec).encode(), compresslevel=2, mtime=0)
            )
            os.replace(tmp, path)
        else:
            rec = json.loads(gzip.decompress(path.read_bytes()))
            checksum = rec.pop("sha256")
            check(
                rec["flags"] == x and digest(encode(rec).encode()) == checksum,
                "Corrupt capture " + key,
            )
            value = reduce_record(rec)
        return value, new

    def batch(self, flags):
        flags = list(flags)
        keys = [self.key(x) for x in flags]
        unique = dict(zip(keys, flags))
        results = {}
        # Only one wave in flight. A timed pause finishes those jobs and resumes
        # on the next invocation with the same manifest and content keys.
        items = list(unique.items())
        for start in range(0, len(items), self.jobs):
            if time.monotonic() >= self.limit:
                raise Pause()
            tasks = {
                self.pool.submit(self.read_or_run, x, k): (k, x)
                for k, x in items[start : start + self.jobs]
            }
            for task in as_completed(tasks):
                key, x = tasks[task]
                value, new = task.result()
                results[key] = value
                g = tuple(
                    x[k]
                    for k in (
                        "cut",
                        "table",
                        "crown",
                        "pavilion",
                        "culet",
                        "lower-half",
                        "girdle",
                        "width",
                        "tilt",
                        "yaw",
                    )
                )
                g += (x.get("fov", 30),)
                check(
                    self.masks.setdefault(g, value["mask"]) == value["mask"],
                    "Detector mask changed",
                )
                check(
                    value["power"] is None or math.isclose(
                        self.powers.setdefault(x["light"], value["power"]),
                        value["power"],
                        rel_tol=2e-12,
                    ),
                    "Integrated emitter power changed",
                )
                self.fresh += int(new)
                if new:
                    self.new_paths += value["paths"]
                self.index[key] = dict(
                    key=key,
                    flags=encode(x),
                    **{
                        k: value[k]
                        for k in ("paths", "mask", "seconds", "power", "reconstruction")
                    },
                    fire=value["metrics"]["fire"],
                )
            self.progress()
        return [results[k] for k in keys]
