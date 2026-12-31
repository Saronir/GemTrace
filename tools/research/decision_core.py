"""Common randomization, append-safe stage manifests and check-only replay."""

import csv
import io
import json
import math
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random

import numpy as np

from .design import CONTROLS, LIGHTS, OBJECTIVES, SCALES, TOL
from .engine import VERSION, atomic, check, digest, supported
from .run import LIMITS

DEFAULT_SEED = 21012026
DRAWS = 10000


def stream(*parts):
    """Deterministic substream per study, role, block and scene."""
    return Random(json.dumps(parts, separators=(",", ":"))).randrange(1, 2**51)


def interval(values, seed=DEFAULT_SEED):
    """Block bootstrap of a mean, with complete paired blocks passed as differences."""
    x = np.asarray(values, dtype=float)
    check(x.ndim == 1 and len(x) > 0 and np.isfinite(x).all(), "Invalid sampling units")
    indices = np.random.default_rng(seed).integers(len(x), size=(DRAWS, len(x)))
    lo, hi = np.quantile(x[indices].mean(axis=1), [0.025, 0.975])
    return {
        "mean": float(x.mean()),
        "sd": float(x.std(ddof=1)) if len(x) > 1 else None,
        "low": float(lo) if len(x) > 1 else None,
        "high": float(hi) if len(x) > 1 else None,
        "n": len(x),
    }


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"


def write_checked(path, content, replay):
    if replay or path.exists():
        check(
            path.is_file() and path.read_bytes() == content.encode(),
            f"Unexpected or missing {path}. Keep existing data and use a new directory for changed settings.",
        )
    else:
        atomic(path, content)


class Session:
    """Seal inputs before rendering. Replay verifies outputs without writing any file."""

    def __init__(self, root, stage, profile, seed, binary, workers, settings, replay=False):
        self.root = Path(root) / stage
        self.stage, self.profile, self.seed, self.settings = stage, profile, seed, settings
        self.replay = replay
        self.binary = None if replay else Path(binary).resolve()
        path = self.root / "protocol.json"
        if replay:
            existing = json.loads(path.read_text())
            self.fingerprint = existing["binary"]
            self.version = existing["version"]
            check(supported(self.version, 17), "Unsupported archive")
        else:
            self.fingerprint = digest(self.binary.read_bytes())
            self.version = VERSION
            check(
                subprocess.check_output([str(self.binary), "--version"], text=True).strip()
                == "GemTrace " + VERSION,
                "Executable version mismatch",
            )
            check(
                path.is_file() or not self.root.exists() or not any(self.root.iterdir()),
                "Choose a fresh output directory",
            )
        self.cfg = {
            "schema": 1,
            "stage": stage,
            "version": self.version,
            "profile": profile,
            "seed": seed,
            "binary": self.fingerprint,
            "settings": settings,
            "limits": LIMITS,
            "scales": SCALES,
            "objectives": OBJECTIVES,
            "lights": LIGHTS,
            "tolerances": TOL,
            "cases": CONTROLS,
            "bootstrap": DRAWS,
        }
        write_checked(path, encode(self.cfg), replay)
        self.stats = {}
        self.logical_paths = self.logical_calls = 0
        self.new_pool = ThreadPoolExecutor(max_workers=workers)
        self.start = time.monotonic()

    def add(self, key, paths, closure, residual, seconds):
        check(
            paths > 0 and math.isfinite(seconds) and seconds >= 0 and closure < 1.0e-9,
            "Invalid run statistics",
        )
        data = (paths, closure, residual, seconds)
        check(self.stats.setdefault(key, data) == data, "A cached trace changed")
        self.logical_paths += paths
        self.logical_calls += 1

    def progress(self, msg):
        print(
            f"{self.stage}  {time.monotonic() - self.start:.1f}s  {msg}  {len(self.stats)} unique arcs",
            flush=True,
        )

    def seal(self, name, value):
        write_checked(self.root / "locks" / (name + ".json"), encode(value), self.replay)

    def table(self, name, rows):
        check(len(rows) > 0, "Empty " + name)
        buf = io.StringIO()
        writer = csv.DictWriter(
            buf, fieldnames=sorted({k for row in rows for k in row}), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)
        write_checked(self.root / (name + ".csv"), buf.getvalue(), self.replay)

    def finish(self, report):
        stats = list(self.stats.values())
        counts = {
            "unique": len(stats),
            "logical": self.logical_calls,
            "paths": sum(v[0] for v in stats),
            "logical_paths": self.logical_paths,
            "closure": max(v[1] for v in stats),
            "residual": max(v[2] for v in stats),
            "summed_seconds": math.fsum(v[3] for v in stats),
        }
        result = dict(protocol=self.cfg, counts=counts, **report)
        write_checked(self.root / "summary.json", encode(result), self.replay)
        self.progress(f"verified {counts['paths']:,} camera paths")
        return result

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.new_pool.shutdown(wait=True, cancel_futures=True)
