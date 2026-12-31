"""Collect paired image, angle and spectral refinements. Python standard library only."""

import argparse
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean

from .convergence import get_record, record_path, stream
from .design import CONTROLS, LIGHTS, NAMES
from .engine import VERSION, arguments, atomic, check, digest, supported
from .run import save

MASTER = 16012026
# Each row is a native acquisition (image side, spectral paths per pixel, views).
# A single dense trajectory contains every sparser angle grid, including the common three poses.
STUDY = (
    (24, 8, 3),
    (24, 32, 33),
    (48, 32, 3),
    (24, 128, 33),
    (96, 32, 3),
    (24, 512, 3),
    (48, 128, 3),
    (24, 2048, 3),
    (96, 128, 3),
    (192, 32, 3),
)
PROFILES = {
    "smoke": (
        2,
        ("studio",),
        ((12, 8, 9), (12, 16, 9), (12, 32, 3), (24, 8, 3), (24, 16, 3), (48, 8, 3)),
    ),
    "study": (6, LIGHTS, STUDY),
    "extended": (
        12,
        LIGHTS,
        tuple((w, n, 33) for w in (24, 48, 96, 192) for n in (8, 32, 128, 512, 2048)),
    ),
}


def protocol(profile, master, binary_hash, version=VERSION):
    check(supported(version, 16), "Unsupported refinement archive")
    n, lights, plan = PROFILES[profile]
    return {
        "version": version,
        "protocol": 1,
        "profile": profile,
        "master": master,
        "binary": binary_hash,
        "replicates": n,
        "lights": list(lights),
        "plan": list(map(list, plan)),
        "cases": {k: list(v) for k, v in CONTROLS.items()},
        "tilt": 8,
        "yaw": 25,
        "probe": 2,
    }


def task(cfg, family, light, rep, width, spp, frames):
    tag = (cfg["master"], "refine-v1", family, light, rep)
    path = stream(*tag, "path")
    wave = stream(*tag, "wavelength")
    scene = {
        "seed": path,
        "offsets": [0.0] * 6,
        "light": light,
        "rotation": 0.0,
        "yaw": float(cfg["yaw"]),
        "observer": 15.0,
    }
    flags = arguments(family, cfg["cases"][family], (width, spp, 0, 0, cfg["probe"]), scene)
    # Only the scene metrics are under study. Skip the independent WLR and primary dispersion map.
    for k in ("wlr-samples", "dispersion-width", "optics"):
        del flags[k]
    flags.update({"frames": frames, "tilt": cfg["tilt"], "signals": "on", "wavelength-seed": wave})
    meta = {
        "family": family,
        "light": light,
        "rep": rep,
        "side": width,
        "spp": spp,
        "views": frames,
        "seed": path,
        "wavelength_seed": wave,
    }
    return meta, flags


def jobs(cfg):
    for width, spp, frames in cfg["plan"]:
        for i in range(cfg["replicates"]):
            for light in cfg["lights"]:
                for family in cfg["cases"]:
                    yield task(cfg, family, light, i, width, spp, frames)


def control_task(cfg, family, light, rep, spp):
    meta, flags = task(cfg, family, light, rep, cfg["plan"][0][0], spp, 3)
    wave = stream(cfg["master"], "refine-v1", family, light, rep, "wavelength-B")
    check(wave != meta["wavelength_seed"], "Wavelength stream collision")
    flags["wavelength-seed"] = meta["wavelength_seed"] = wave
    return meta, flags


def control_jobs(cfg):
    """Change only wavelength jitter on the three common poses at base resolution."""
    for row, _ in jobs(cfg):
        if row["side"] == cfg["plan"][0][0]:
            yield control_task(cfg, row["family"], row["light"], row["rep"], row["spp"])


def validate(d, flags, expected_version=VERSION):
    """Check native inputs, per-pane angles, energy and path counts before caching."""
    r, m = d["render"], d["performance"]
    rock = m["rocking"]
    views = rock["panes"]
    n = flags["frames"]
    check(
        d["version"] == expected_version and d["material"] == "diamond" and d["cut"] == flags["cut"],
        "Wrong executable or family",
    )
    check(d["geometry"]["watertight"] and d["geometry"]["convex"], "Invalid geometry")
    columns = (
        "table_ratio",
        "crown_angle_deg",
        "pavilion_angle_deg",
        "culet_ratio",
        "lower_half_ratio",
        "girdle_ratio",
    )
    check(
        all(
            math.isclose(d["cut_parameters"][col], flags[key], abs_tol=1e-12)
            for key, col in zip(NAMES, columns, strict=True)
        ),
        "Geometry changed",
    )
    check(
        all(
            r[k] == flags[k.replace("_", "-")]
            for k in (
                "seed",
                "width",
                "spp",
                "backend",
                "precision",
                "light",
                "yaw",
                "polarization",
                "max_depth",
                "elevation",
            )
        )
        and r["height"] == flags["width"]
        and r["wavelength_seed"] == flags["wavelength-seed"]
        and r["observer_deg"] == flags["observer"]
        and r["observer_opacity"] == flags["observer-opacity"]
        and r["light_rotation_deg"] == 0
        and r["dispersion_scale"] == 1,
        "Render input mismatch",
    )
    check(
        len(views) == rock["frames"] == n and rock["axes"] == 1 and rock["transitions"] == n - 1,
        "Arc length mismatch",
    )
    check(
        m["paths"] == 2 * n * flags["width"] ** 2 * flags["spp"]
        and not m["depth_terminated"]
        and not d["statistics"]["medium_errors"],
        "Path budget or termination error",
    )
    for i, pane in enumerate(views):
        angle = flags["tilt"] * (2 * i / (n - 1) - 1)
        check(
            pane["frame"] == i
            and pane["axis"] == 0
            and pane["light"] == flags["light"]
            and pane["tilt"] == angle
            and pane["elevation"] == (90 - abs(angle) if angle else 89.9)
            and pane["yaw"] == math.remainder(flags["yaw"] + (180 if angle < 0 else 0), 360),
            "Incorrect view angle",
        )
        for key in ("brightness", "fire", "extinction", "return", "window"):
            check(math.isfinite(pane[key]) and pane[key] >= 0, "Invalid " + key)
        if i:
            check(0 <= pane["motion"] <= 1 and pane["matched_facets"] > 0, "Invalid transition")
    closure = abs(1 - sum(m[k] for k in ("return", "leakage", "glare", "absorbed", "residual")))
    check(closure < 1e-9 and m["probe_grid"] == flags["probe-grid"], "Probe closure or grid mismatch")
    for k in ("brightness", "fire", "extinction", "return"):
        check(math.isclose(mean(p[k] for p in views), m[k], abs_tol=1e-12), "Inconsistent native " + k)
    check(
        math.isclose(rock["motion"], mean(p["motion"] for p in views[1:]), abs_tol=1e-12),
        "Inconsistent native motion",
    )
    return {"paths": m["paths"], "closure": closure, "residual": m["residual"], "seconds": m["seconds"]}


def record(out, cfg, flags, binary=None):
    return get_record(
        out,
        cfg,
        flags,
        binary,
        reduce_report=lambda d, f: validate(d, f, cfg["version"] if binary is None else VERSION),
    )


def run(out, profile, master, binary, workers, *, control_only=False):
    cfg = protocol(profile, master, digest(binary.read_bytes()))
    manifest = out / "protocol.json"
    encoded = json.dumps(cfg, indent=2, sort_keys=True)
    if manifest.exists():
        check(
            manifest.read_text() == encoded,
            "Profile, seed or executable changed. Use a fresh directory.",
        )
    else:
        check(not out.exists() or not any(out.iterdir()), "Unknown output directory")
        atomic(manifest, encoded)

    def execute(job):
        row, flags = job
        stats, _, _ = record(out, cfg, flags, binary)
        return {**row, **stats, "raw": record_path(out, flags).name}

    batches = [("calls", jobs), ("controls", control_jobs)]
    start = time.monotonic()
    arcs = paths = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for name, generate in batches:
            if control_only and name == "calls":
                continue
            tasks = list(generate(cfg))
            rows = []
            for item in pool.map(execute, tasks):
                rows.append(item)
                if len(rows) % 6 == 0 or len(rows) == len(tasks):
                    print(
                        f"{time.monotonic() - start:.1f}s | {name} {len(rows)}/{len(tasks)} | {item['side']}px {item['spp']} spp {item['views']} views",
                        flush=True,
                    )
            save(out / (name + ".csv"), rows)
            arcs += len(rows)
            paths += sum(r["paths"] for r in rows)
    print(f"Checked {arcs} arcs, {paths:,} camera paths")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--profile", choices=PROFILES, default="smoke")
    p.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    p.add_argument("--seed", type=int, default=MASTER)
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--plan", action="store_true", help="Show required camera paths without rendering")
    opt = p.parse_args()
    if not 1 <= opt.jobs <= 256:
        p.error("Use 1 to 256 workers")
    if opt.plan:
        cfg = protocol(opt.profile, opt.seed, "")
        task_list = [*jobs(cfg), *control_jobs(cfg)]
        print(
            len(task_list),
            "arcs,",
            sum(x["side"] ** 2 * 2 * x["spp"] * x["views"] for x, _ in task_list),
            "camera paths",
        )
    else:
        run(opt.output, opt.profile, opt.seed, opt.binary.resolve(), opt.jobs)
