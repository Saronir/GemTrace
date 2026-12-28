"""Run the fixed-scene study with split spectrum and transport streams and retained linear images."""

import argparse
import gzip
import json
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random

from .design import CONTROLS
from .engine import VERSION, arguments, atomic, check, digest, summarize
from .run import save

# Width, light rigs, levels to fit, independent transport seeds per level, reference spp, reference seeds.
PROFILES = {
    "smoke": (12, ("studio",), (8, 16, 32), 4, 64, 2),
    "study": (24, ("studio", "stripboxes"), (8, 32, 128, 512), 12, 2048, 4),
    # Additional independent reference for checking the study's finite reference sensitivity.
    "reference": (24, ("studio", "stripboxes"), (), 0, 8192, 4),
    "extended": (
        32,
        ("studio", "soft-window", "stripboxes"),
        (8, 16, 32, 64, 128, 256, 512, 1024, 2048),
        32,
        8192,
        8,
    ),
}


def stream(seed, group, family, light, i, name):
    # A and B share camera and path random numbers. Only the wavelength draw differs.
    return Random(f"convergence.1/{seed}/{group}/{family}/{light}/{i}/{name}").randrange(1, 2**52)


def protocol(profile, seed, fp, version=VERSION):
    check(version in ("0.15.0", VERSION), "Unsupported spectral archive")
    width, lights, levels, reps, ref, nref = PROFILES[profile]
    return {
        "version": version,
        "protocol": 1,
        "binary": fp,
        "profile": profile,
        "master": seed,
        "width": width,
        "lights": list(lights),
        "levels": list(levels),
        "replicates": reps,
        "reference_spp": ref,
        "reference_count": nref,
        "cases": {f: list(x) for f, x in CONTROLS.items()},
    }


def jobs(cfg):
    for spp in [*cfg["levels"], cfg["reference_spp"]]:
        reference = spp == cfg["reference_spp"]
        group = "reference" if reference else "sweep"
        if cfg["profile"] == "reference":
            group = "reference-check"
        for i in range(cfg["reference_count"] if reference else cfg["replicates"]):
            for f, x in cfg["cases"].items():
                for light in cfg["lights"]:
                    for arm in ["A"] if reference else ["A", "B"]:
                        tag = cfg["master"], group, f, light, i
                        scene = {
                            "seed": stream(*tag, "path"),
                            "offsets": [0.0] * 6,
                            "light": light,
                            "rotation": 0.0,
                            "yaw": 25.0,
                            "observer": 15.0,
                        }
                        spec = (cfg["width"], spp, 4096, 48, 4)
                        flags = arguments(f, x, spec, scene)
                        flags.update({"signals": "on", "wavelength-seed": stream(*tag, arm)})
                        yield (
                            {
                                "case": f + "-" + light,
                                "family": f,
                                "light": light,
                                "group": group,
                                "rep": i,
                                "arm": arm,
                                "spp": spp,
                                "seed": scene["seed"],
                                "wavelength_seed": flags["wavelength-seed"],
                            },
                            flags,
                        )


def record_path(out, flags):
    return out / "signals" / (digest(json.dumps(flags, sort_keys=True).encode()) + ".json.gz")


def get_record(out, cfg, flags, binary=None, *, reduce_report=None):
    path = record_path(out, flags)
    if path.is_file():
        data = json.loads(gzip.decompress(path.read_bytes()))
        checksum = data.pop("sha256")
        check(digest(json.dumps(data, sort_keys=True).encode()) == checksum, "Corrupt signal record")
        check(data["binary"] == cfg["binary"] and data["flags"] == flags, "Signal input mismatch")
    else:
        check(binary is not None, f"Missing raw signal record {path.name}")
        with tempfile.TemporaryDirectory(prefix="gt-converge-") as tmp:
            report = Path(tmp) / "arc.json"
            argv = [
                str(binary),
                "analyze",
                *[t for k, v in flags.items() for t in ("--" + k, str(v))],
                "--output",
                str(report),
            ]
            run = subprocess.run(argv, check=False, text=True, capture_output=True, timeout=3600)
            if run.returncode:
                raise RuntimeError(" ".join(argv) + "\n" + run.stderr[-1200:])
            data = {
                "binary": cfg["binary"],
                "flags": flags,
                "report": json.loads(report.read_text()),
                "linear": (report.parent / "arc-signals.csv").read_text(),
            }
    d = data["report"]
    check(
        d["render"]["wavelength_seed"] == flags["wavelength-seed"]
        and d["render"]["height"] == flags["width"],
        "Unexpected spectrum or height",
    )
    if reduce_report is None:
        q = summarize(d, flags, cfg["version"] if binary is None else VERSION)
    else:
        q = reduce_report(d, flags)
    if not path.exists():
        data["sha256"] = digest(json.dumps(data, sort_keys=True).encode())
        path.parent.mkdir(exist_ok=True, parents=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as file:
            file.write(
                gzip.compress(json.dumps(data, allow_nan=False).encode(), compresslevel=4, mtime=0)
            )
        Path(file.name).replace(path)
    return q, d, data["linear"]


def run(out, profile, seed, binary, workers):
    start = time.monotonic()
    cfg = protocol(profile, seed, digest(binary.read_bytes()))
    manifest = out / "protocol.json"
    payload = json.dumps(cfg, indent=2, sort_keys=True)
    if manifest.exists():
        check(manifest.read_text() == payload, "Protocol or binary changed. Use a new directory.")
    else:
        check(not out.exists() or not any(out.iterdir()), "Unrecognized directory")
        atomic(manifest, payload)

    def evaluate(task):
        item, flags = task
        metrics, _, _ = get_record(out, cfg, flags, binary)
        return dict(**item, **metrics, raw=record_path(out, flags).name)

    rows = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for row in pool.map(evaluate, jobs(cfg)):
            rows.append(row)
            if len(rows) % 8 == 0:
                print(
                    f"{time.monotonic() - start:.1f}s | {len(rows)} arcs | {row['spp']} spp", flush=True
                )
    save(out / "calls.csv", rows)
    print(f"{len(rows)} checked arcs, {sum(q['paths'] for q in rows)} spectral paths", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--profile", choices=PROFILES, default="smoke")
    p.add_argument("--seed", type=int, default=15012026)
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    if not 1 <= a.jobs <= 256:
        p.error("Require 1..256 workers")
    run(a.output, a.profile, a.seed, a.binary.resolve(), a.jobs)
