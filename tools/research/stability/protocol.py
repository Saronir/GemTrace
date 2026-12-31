"""Frozen plans for the independent stability experiment. No renderer imported."""

from dataclasses import asdict, dataclass

from ..design import CONTROLS, LIGHTS, OBJECTIVES, SCALES
from ..engine import VERSION, check
from ..firelab.protocol import LIMITS, scene_flags
from ..firelab.protocol import ROOT as ROOT
from ..firelab.protocol import encode as encode

DEFAULT_OUT = "results/stability-work"
SCHEMA = "stability-1"
METHODS = ("random", "nsga2")
BOUNDS = (0.40, 0.85)
METRICS = ("fire", "motion", "brightness", "extinction")
# Exact v0.23.0 night selections, seed 2301, shared NSGA-II, blocks 0 and 2.
LOCKS = {
    "oec-b0": (0.5041601393, 41.2899632226, 41.0915968823, 0.0678186327, 0.5118827445, 0.03),
    "oec-b2": (0.4542393891, 39.2519719237, 39.9852831092, 0.0437032818, 0.5164261104, 0.03),
}
FIXED = {}
for family, levels in (("oec", (40, 60, 65)), ("round", (50, 75, 80))):
    g = CONTROLS[family]
    for pct in levels:
        FIXED[f"{family}-{pct}"] = (*g[:4], pct / 100, g[5])
FIXED.update(LOCKS)
CONTROLS_BY_ID = ("oec-60", "round-75")


@dataclass(frozen=True)
class Design:
    sides: tuple
    fixed_spp: int
    budget_spp: int  # equal total paths, expressed at the coarsest resolution
    repeats: int
    ref_side: int
    chunk: int
    chunks: int
    stacks: int
    trials: int
    starts: int
    population: int
    generations: int
    train: int
    confirm: int
    wlr: int
    dispersion: int
    density: int  # last directional probe grid is 8 x density per axis
    divisions: int


PROFILES = {
    "smoke": Design((12, 24), 8, 32, 2, 12, 32, 16, 2, 2, 1, 3, 2, 8, 16, 512, 16, 24, 4),
    "pilot": Design((16, 32, 64), 32, 128, 3, 16, 256, 16, 2, 3, 2, 4, 2, 16, 64, 2048, 24, 48, 8),
    "work": Design(
        (16, 32, 64, 128), 128, 2048, 4, 24, 2048, 128, 3, 6, 6, 12, 4, 32, 512, 8192, 48, 96, 8
    ),
}


def grid_arms(s):
    # Equal ray count per *common* detector cell across sides.
    return {
        "matched-spp": [(w, s.fixed_spp) for w in s.sides],
        "matched-paths": [(w, s.budget_spp // (w // s.sides[0]) ** 2) for w in s.sides],
    }


def probes(s):
    # 16x4 and 32x2 are a matched-density control. Likewise for 24x4 and 48x2.
    return [
        (16, 2),
        (24, 2),
        (16, 4),
        (32, 2),
        (24, 4),
        (48, 2),
        (24, 8),
        *((w, 8) for w in (48, 96) if w <= s.density),
    ]


def stages(s):
    # Hold optics sampling fixed across this factorial. Independent repeats
    # for selection and audit. Neither participates in fresh search training.
    return {
        "screen": (16, s.train, s.repeats),
        "more-rays": (16, s.confirm, s.repeats),
        "more-pixels": (24, s.train, s.repeats),
        "select": (24, s.confirm, s.repeats),
        "audit": (24, s.confirm, s.repeats),
    }


def manifest(profile, master, stacks, binary):
    s = PROFILES[profile]
    stacks = s.stacks if stacks is None else stacks
    check(type(stacks) is int and 2 <= stacks <= 16, "Use 2..16 independent stacks")
    check(type(master) is int and 0 < master < 2**52, "Use a seed in [1, 2^52)")
    return dict(
        schema=SCHEMA,
        version=VERSION,
        profile=profile,
        master=master,
        settings={**asdict(s), "stacks": stacks},
        binary=binary,
        fixed=FIXED,
        references=CONTROLS_BY_ID,
        limits=LIMITS,
        lights=LIGHTS,
        objectives=OBJECTIVES,
        scales=SCALES,
        methods=METHODS,
        lower_bounds=BOUNDS,
        probes=probes(s),
        stages=stages(s),
        detectors=grid_arms(s),
    )


def plan(m):
    s = PROFILES[m["profile"]]
    designs = len(FIXED) + len(METHODS) * len(CONTROLS) * s.starts
    lights = len(LIGHTS)
    scenes = lights * len(CONTROLS_BY_ID)
    rows = []

    def add(title, count, budgets):
        rows.append(
            dict(
                stage=title,
                arcs=count * len(budgets),
                paths=6 * count * sum(w * w * n for w, n in budgets),
            )
        )

    add(
        "Fresh search",
        (designs - len(FIXED)) * s.population * s.generations * lights,
        [(16, s.train)],
    )
    add("Directional grids", designs, [(w, 8) for w, _ in probes(s)])
    add(
        "Feasibility + weights",
        designs * lights,
        [(w, n) for w, n, reps in stages(s).values() for _ in range(reps)],
    )
    add(
        "Detector controls",
        len(FIXED) * lights * s.repeats,
        sorted({p for arm in grid_arms(s).values() for p in arm}),
    )
    add(
        "Independent references",
        scenes * m["settings"]["stacks"] * s.chunks,
        [(s.ref_side, s.chunk)],
    )
    add("Held-out predictions", scenes * s.trials * 12, [(s.ref_side, s.chunk)])
    return dict(stages=rows, arcs=sum(x["arcs"] for x in rows), paths=sum(x["paths"] for x in rows))


def flags(m, name, light, width, spp, role, *keys, geometry=None, grid=2, optics=None):
    family = name.split("-")[0]
    # Explicit stream roles separate train, select, audit, target and reference.
    g = FIXED[name] if geometry is None else geometry
    opts = scene_flags(
        family, g, light, width, spp, (SCHEMA, m["master"], role, light, *keys), optics=optics
    )
    opts["probe-grid"] = grid
    return opts
