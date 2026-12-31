"""Matched scenes and deterministic path counts for the optional work sweep."""

from ..engine import VERSION, check
from ..certification.protocol import ANCHORS
from ..robustness.protocol import flags

SCHEMA = "scintillation-1"
DEFAULT_OUT = "results/scintillation-work"
PROFILES = ("smoke", "pilot", "work")
THRESHOLDS = (1.5, 2.0, 3.0)
RIGS = ("studio", "stripboxes", "soft-window")


def manifest(profile, master, binary):
    check(type(master) is int and 0 < master < 2**52, "Invalid seed")
    check(profile in PROFILES, "Invalid profile")
    widths, cell, side, step, spp, lights, cuts, wlr = {
        "smoke": ([12, 24], 32, 12, 2.0, 8, 1, 2, 256),
        "pilot": ([24, 48, 96], 256, 24, 0.5, 32, 2, 3, 2048),
        "work": ([24, 48, 96, 192, 384], 4096, 48, 0.125, 64, 3, 3, 8192),
    }[profile]
    return dict(
        schema=SCHEMA,
        version=VERSION,
        profile=profile,
        master=master,
        binary=binary,
        widths=widths,
        cell_spp=cell,
        temporal_side=side,
        spp=spp,
        field=30.0,
        blur=60.0,
        yaw=25.0,
        speed=8.0,
        repeats=2,
        angles=[0.125 + step * j for j in range(round(16 / step) + 1)],
        steps=[s for s in (0.125, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0) if s >= step],
        thresholds=THRESHOLDS,
        lights=RIGS[:lights],
        wlr=wlr,
        anchors={
            name: ANCHORS[name] for name in ("oec-5375", "round-40", "oec-n2")[:cuts]
        },
    )


def cells(m):
    for name in sorted(m["anchors"]):
        for light in m["lights"]:
            yield name, light


def spatial(m, name, light, repeat, width):
    base = m["widths"][0]
    factor = width // base
    return flags(
        m,
        name,
        light,
        width,
        m["cell_spp"] // factor**2,
        SCHEMA + "-spatial",
        repeat,
        width,
        g=m["anchors"][name],
        optics=(m["wlr"], max(32, base * 2)) if width == base else None,
    )


def temporal(m, name, light, repeat, angle):
    # Hold random numbers fixed along the path. The repeat, rather than the
    # angle, identifies the independent stream. All coarser steps reuse frames.
    return flags(
        m,
        name,
        light,
        m["temporal_side"],
        m["spp"],
        SCHEMA + "-rock",
        repeat,
        g=m["anchors"][name],
        tilt=angle,
        yaw=m["yaw"],
    )


def plan(m):
    count = len(list(cells(m))) * m["repeats"]
    a = count * len(m["widths"])
    b = count * len(m["angles"])
    rows = [
        dict(
            stage="Spatial", arcs=a, paths=6 * a * m["widths"][0] ** 2 * m["cell_spp"]
        ),
        dict(
            stage="Temporal", arcs=b, paths=6 * b * m["temporal_side"] ** 2 * m["spp"]
        ),
    ]
    return dict(stages=rows, arcs=a + b, paths=sum(x["paths"] for x in rows))
