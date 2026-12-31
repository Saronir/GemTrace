"""Frozen designs and upper budgets. Importable by the standard-library viewer."""

import math
from dataclasses import asdict, dataclass

from ..design import SCALES
from ..engine import VERSION, check
from ..firelab.protocol import LIMITS, scene_flags

SCHEMA = "robustness-1"
DEFAULT_OUT = "results/robustness-night"
# The first four are the exact controls retained from the v0.24 work run.
ANCHORS = {
    "oec-r5": (
        0.4636602411,
        41.1884938251,
        39.804906231,
        0.0457036466,
        0.5040645434,
        0.03,
    ),
    "oec-n2": (
        0.4801612494,
        40.2167372818,
        39.373725662,
        0.0398499953,
        0.5694522299,
        0.03,
    ),
    "round-n4": (
        0.5736561976,
        35.6346001467,
        41.0592926525,
        0.0005437197,
        0.4013431087,
        0.03,
    ),
    "round-50": (0.53, 36.75, 41.4, 0.0, 0.50, 0.03),
}
CASES = {
    "oec-r5": ("studio", ANCHORS["oec-r5"]),
    "round-n4": ("office", ANCHORS["round-n4"]),
    "oec-fresh": ("light-tent", (0.49, 40.6, 40.1, 0.033, 0.615, 0.03)),
    "round-fresh": ("stripboxes", (0.56, 34.4, 40.82, 0.004, 0.705, 0.03)),
}
HORIZONS = (2, 8, 32)
METHODS = ("random", "nsga2")
SHIFTS = ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75))


@dataclass(frozen=True)
class Profile:
    width: int
    cases: int
    rigs: tuple
    trials: int
    fire: tuple
    motion: tuple
    arcs: tuple
    reference: int
    levels: int
    cell_budget: int
    tilts: tuple
    step: float
    grid: int
    scan_spp: int
    fixed: tuple
    lengths: tuple
    starts: int
    population: int
    generations: int
    train: int
    confirm: int
    repeats: int
    wlr: int


PROFILES = {
    "smoke": Profile(
        12,
        2,
        ("studio",),
        2,
        (32, 64),
        (16, 32),
        (1, 8),
        64,
        2,
        32,
        (0.1, 8),
        45,
        24,
        8,
        (0.35, 0.4, 0.5),
        (0.35, 0.5),
        1,
        2,
        2,
        8,
        8,
        1,
        256,
    ),
    "pilot": Profile(
        16,
        4,
        ("studio", "soft-window"),
        2,
        (32, 128),
        (32, 128),
        (1, 4, 8),
        512,
        2,
        128,
        (0.1, 4, 8),
        22.5,
        32,
        16,
        (0.3, 0.35, 0.4, 0.5, 0.6, 0.75, 0.85),
        (0.35, 0.4, 0.5),
        2,
        3,
        2,
        8,
        32,
        2,
        512,
    ),
    "night": Profile(
        24,
        4,
        ("studio", "soft-window", "stripboxes"),
        4,
        (128, 1024, 8192),
        (32, 128, 512, 2048),
        (1, 4, 8),
        16384,
        3,
        2048,
        (0.1, 2, 4, 6, 8),
        5,
        96,
        64,
        tuple(i / 1000 for i in range(300, 400, 25))
        + tuple(i / 10000 for i in range(4000, 8501, 125)),
        tuple(i / 100 for i in range(30, 86, 5)),
        3,
        6,
        3,
        32,
        256,
        2,
        8192,
    ),
}


def pitch(fov, width):
    return math.degrees(2 * math.atan(math.tan(math.radians(fov * 0.5)) / width)) * 60


def split_yaws(s, split):
    count = round(45 / s.step)
    return [
        s.step * (i + (0.5 if split == "audit" else 0))
        for i in range(count + (split == "select"))
    ]


def manifest(profile, master, binary, fov=30.0, blur=60.0):
    s = PROFILES[profile]
    check(type(master) is int and 0 < master < 2**52, "Use a seed in [1,2^52)")
    check(
        5 <= fov <= 60 and 0 <= blur <= 300,
        "Use field 5..60 degrees and blur 0..300 arcmin",
    )
    finest = s.width << (s.levels - 1)
    # The largest sensitivity PSF has FWHM 2B. Match the native tangent-plane bound.
    sigma = (
        finest
        * math.tan(math.radians((blur or 60) / 60))
        / (math.tan(math.radians(fov / 2)) * math.sqrt(8 * math.log(2)))
    )
    check(finest <= 1024 and sigma <= 64, "Too much detector blur for the finest grid")
    return {
        "schema": SCHEMA,
        "version": VERSION,
        "profile": profile,
        "master": master,
        "binary": binary,
        "settings": asdict(s),
        "cases": dict(list(CASES.items())[: s.cases]),
        "anchors": ANCHORS,
        "field": fov,
        "blur": blur,
        "psfs": (0.0, blur or 60.0, 2 * (blur or 60.0)),
        "limits": LIMITS,
        "scales": SCALES,
        "horizons": HORIZONS,
        "power": 0.5,
        "phases": SHIFTS,
        "methods": METHODS,
        "yaws": {a: split_yaws(s, a) for a in ("select", "audit")},
    }


def flags(
    m,
    name,
    light,
    width,
    spp,
    role,
    *keys,
    g=None,
    tilt=8,
    yaw=25,
    blur=None,
    optics=None,
    grid=2,
):
    x = scene_flags(
        name.split("-")[0],
        g if g is not None else CASES[name][1],
        light,
        width,
        spp,
        (SCHEMA, m["master"], role, light, *keys),
        optics=optics,
    )
    x.update(
        {
            "yaw": yaw,
            "tilt": tilt,
            "fov": m["field"],
            "probe-grid": grid,
            "detector-fwhm": m["blur"] if blur is None else blur,
        }
    )
    if light not in ("studio", "soft-window", "stripboxes"):
        x["box-power"] = "native"
    return x


def target_chunks(total):
    # A trial never places 262,144 spp inside one uninterruptible native job.
    return [min(total - i, 8192) for i in range(0, total, 8192)]


def plan(m):
    s = PROFILES[m["profile"]]
    w = s.width
    rows = []

    def add(title, n, width, budgets):
        rows.append(
            {
                "stage": title,
                "arcs": n * len(budgets),
                "paths": n * 6 * width * width * sum(budgets),
            }
        )

    for k in range(s.levels):
        add(
            "Detector at " + str(w << k),
            s.cases * s.repeats * 3,
            w << k,
            [s.cell_budget // 4**k],
        )
    add(
        "Finite fire",
        s.cases * s.trials,
        w,
        [
            p
            for n in s.fire
            for p in (
                [n // 4] * 4 + [a for r in HORIZONS for a in target_chunks(n * r)]
            )
        ],
    )
    add(
        "Motion",
        s.cases * len(s.arcs),
        w,
        [s.reference] * 2 + [n // 2 for n in s.motion for _ in range(4 * s.trials)],
    )
    blocks = 2 * len(s.lengths) * s.starts * 2
    add(
        "Paired search",
        blocks * s.population * s.generations * len(s.rigs),
        min(w, 16),
        [s.train],
    )
    candidates = blocks + len(ANCHORS) * (len(s.fixed) + 1)
    add("Selection and audit", candidates * 2 * s.repeats * len(s.rigs), w, [s.confirm])
    designs = len(ANCHORS) + 2
    views = designs * sum(len(v) for v in m["yaws"].values()) * len(s.tilts)
    add("Angular exposures", views * len(s.rigs), w, [s.scan_spp])
    # Per split, retest the largest fine-grid fraction at three denser sizes and four phases.
    grids = views * 6 + designs * 2 * 7
    probes = (
        views * (1 + 4 + 4) + designs * 2 * (4**2 + 8**2 + 16**2 + 4 * 4**2)
    ) * s.grid**2
    return {
        "arcs": sum(v["arcs"] for v in rows),
        "paths": sum(v["paths"] for v in rows),
        "stages": rows,
        "grids": grids,
        "probes": probes,
    }
