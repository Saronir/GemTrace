"""Fixed geometries, independent streams and equal-camera-path trial designs."""

import json
from dataclasses import asdict, dataclass
from itertools import product
from math import isfinite
from pathlib import Path

from ..design import CONTROLS, LIGHTS
from ..engine import VERSION, arguments, check, digest


@dataclass(frozen=True)
class Study:
    side: int
    levels: tuple
    repeats: int
    chunk: int
    chunks: int
    native: tuple
    # Lower-half slices and constrained search controls
    lengths: tuple
    starts: int
    population: int
    generations: int
    train: int
    confirm: int
    validation: int
    wlr: int
    grid: int


PROFILES = {
    "smoke": Study(
        12,
        (8, 32, 128),
        4,
        128,
        16,
        (256, 512, 1024),
        (0.4, 0.6, 0.75, 0.85),
        2,
        3,
        2,
        8,
        32,
        1,
        512,
        16,
    ),
    "pilot": Study(
        16,
        (8, 32, 128, 512),
        6,
        512,
        16,
        (2048, 4096, 8192),
        (0.4, 0.45, 0.5, 0.54, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85),
        3,
        5,
        3,
        16,
        128,
        2,
        2048,
        24,
    ),
    "night": Study(
        24,
        (8, 32, 128, 512, 2048),
        8,
        2048,
        128,
        (65536, 131072, 262144),
        tuple(round(0.4 + i * 0.025, 4) for i in range(19)),
        6,
        12,
        4,
        32,
        512,
        4,
        8192,
        48,
    ),
}
# All renderings use the same normalized controls unless one coordinate is swept.
SCALES = {
    "box-width": (0.5, 2.0),
    "box-height": (0.5, 2.0),
    "box-balance": (0.5, 2.0),
    "light-softness": (0.15, 0.65),
    "light-fill": (0.25, 2.0),
    "observer": (0.0, 25.0),
}
LIMITS = (0.68, 0.35, 0.02)
ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUT = "results/fire-night"


def encode(x):
    return json.dumps(x, sort_keys=True, allow_nan=False, separators=(",", ":"))


def seed(*keys):
    return int(digest(encode(keys).encode())[:13], 16) or 1


def specimens(filename=None):
    out = {"control": {f: list(g) for f, g in CONTROLS.items()}}
    if filename:
        obj = json.loads(Path(filename).read_text())
        check(
            isinstance(obj, dict) and obj.keys() == CONTROLS.keys(),
            "Expected lock-specimens.json with oec and round",
        )
        for g in obj.values():
            check(
                isinstance(g, list)
                and len(g) == 6
                and all(type(v) in (int, float) and isfinite(v) for v in g),
                "Bad specimen vector",
            )
        out["finalist"] = obj
    return out


def variants(profile):
    yield "base", {}
    for name, values in SCALES.items():
        for value in values[:1] if profile == "smoke" else values:
            yield f"{name} {value:g}", {name: value}


def methods():
    for k in (1, 2, 4, 8, 16, 32):
        yield "allocation", f"{k} wavelengths", k, "iid", "packet"
    for p, w in product(("iid", "stratified", "sobol"), ("packet", "jittered", "iid")):
        yield "variance", f"{p} / {w}", 8, p, w
    yield "variance", "iid / iid (1)", 1, "iid", "iid"


def scene_flags(
    family,
    geometry,
    light,
    side,
    n,
    stream,
    *,
    panel=None,
    packet=8,
    pixel="iid",
    wave="packet",
    optics=None,
):
    arch = {
        "seed": seed(*stream, "path"),
        "offsets": [0.0] * 6,
        "light": light,
        "rotation": 0.0,
        "yaw": 25.0,
        "observer": 15.0,
    }
    x = arguments(family, geometry, (side, n, *(optics or (0, 0)), 2), arch)
    if not optics:
        for k in ("wlr-samples", "dispersion-width", "optics"):
            del x[k]
    x.update(
        {
            "signals": "on",
            "wavelength-seed": seed(*stream, "wave"),
            "packet-size": packet,
            "pixel-sampler": pixel,
            "wave-sampler": wave,
            "box-power": "fixed",
        }
    )
    x.update(panel or {})
    return x


def manifest(profile, master, stacks, anchors, binary):
    s = PROFILES[profile]
    check(
        1 <= stacks <= 16 and 0 < master < 2**52,
        "Use 1..16 stacks and a positive seed below 2^52",
    )
    return {
        "schema": "firelab-1",
        "version": VERSION,
        "profile": profile,
        "settings": asdict(s),
        "master": master,
        "stacks": stacks,
        "specimens": anchors,
        "lights": LIGHTS,
        "variants": list(variants(profile)),
        "methods": list(methods()),
        "limits": LIMITS,
        "binary": binary,
    }


def plan(m):
    s = PROFILES[m["profile"]]
    anchors = len(m["specimens"])
    cases = len(LIGHTS) * len(CONTROLS) * anchors
    # Unit is one paired three-view arc. Camera count excludes auxiliary maps and probes.
    rows = []

    def add(name, arcs, spp, side):
        rows.append({"stage": name, "arcs": arcs, "paths": 6 * side**2 * spp})

    depth = s.chunks * m["stacks"]
    add("depth", cases * depth, cases * depth * s.chunk, s.side)
    add(
        "single renders",
        2 * anchors * len(s.native),
        2 * anchors * sum(s.native),
        s.side,
    )
    nv = len(m["variants"])
    add(
        "illumination",
        cases * (nv * len(s.levels) * s.repeats + (nv - 1) * 4),
        cases * (nv * sum(s.levels) * s.repeats + (nv - 1) * 4 * s.chunk),
        s.side,
    )
    # Eight-wavelength iid/packet rows reuse the illumination baseline.
    for name in ("allocation", "variance"):
        k = sum(
            1
            for t, _, packet, p, w in methods()
            if t == name and (packet, p, w) != (8, "iid", "packet")
        )
        levels = [n for n in s.levels if n >= 32]
        add(
            name,
            cases * k * len(levels) * s.repeats,
            cases * k * sum(levels) * s.repeats,
            s.side,
        )
    # Upper bounds before duplicate elimination across paired proposals.
    add(
        "lower-half slices",
        cases * s.validation * len(s.lengths),
        cases * s.validation * len(s.lengths) * s.confirm,
        s.side,
    )
    train = 2 * 2 * 2 * s.starts * s.population * s.generations * len(LIGHTS)
    add("search training", train, train * s.train, 12 if s.side == 12 else 16)
    held = 2 * 2 * 2 * s.starts * len(LIGHTS) * s.validation
    add("search checks", held, held * s.confirm, s.side)
    return {
        "stages": rows,
        "arcs": sum(x["arcs"] for x in rows),
        "paths": sum(x["paths"] for x in rows),
    }
