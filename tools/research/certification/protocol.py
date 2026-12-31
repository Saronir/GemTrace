"""Matched directional protocols for N2 and the independent P008 study."""

from ..engine import VERSION, check
from ..robustness.protocol import ANCHORS as PREVIOUS, LIMITS, SHIFTS, flags

SCHEMA = "certification-1"
DEFAULT_OUT = "results/certification-work"
PROFILES = ("smoke", "pilot", "audit", "work", "p008", "steep", "p093", "n2")
AUDITS = ("audit", "p008", "steep", "p093", "n2")
# Highest two-repeat proxy-feasible candidate from the 0.26.0 work sweep.
P008 = (0.4710314321, 39.6593328139, 39.5466008855, 0.0414110812, 0.5065280776, 0.03)
N2 = PREVIOUS["oec-n2"]
STEEP = (N2[0], N2[1], 39.573725662, N2[3], 0.5375, N2[5])
P093 = (0.4688374848, 40.3471254001, 39.3913220022, 0.0408892959, 0.5168285029, 0.03)
ANCHORS = {
    "oec-5375": (*N2[:4], 0.5375, N2[5]),
    "oec-n2": N2,
    "round-40": (0.5634875641, 35.9763657907, 41.1369039685, 0.0002552149, 0.4, 0.03),
    "oec-r5": PREVIOUS["oec-r5"],
    "oec-55": (0.474055168, 41.3715682992, 39.0576212425, 0.0364884839, 0.55, 0.03),
}


def manifest(profile, master, binary, fov=30.0, blur=60.0):
    check(
        profile in PROFILES and type(master) is int and 0 < master < 2**52,
        "Select a known profile and integer seed in [1,2^52)",
    )
    check(
        5 <= fov <= 60 and 0 < blur <= 300,
        "Field 5..60 degrees, blur in (0,300] arcmin",
    )
    width, grid, spp, step, tilts, rigs, count = {
        "smoke": (12, 24, 8, 45, [0.1, 8], 1, 1),
        "pilot": (16, 32, 16, 22.5, [0.1, 4, 8], 2, 2),
    }.get(
        profile, (24, 96, 64, 5, [0.1, 2, 4, 6, 8], 3, 1 if profile == "audit" else 5)
    )
    size = round(45 / step)
    m = dict(
        schema=SCHEMA,
        version=VERSION,
        master=master,
        profile=profile,
        binary=binary,
        field=fov,
        blur=blur,
        limits=LIMITS,
        width=width,
        grid=grid,
        scan_spp=spp,
        tilts=tilts,
        rigs=["studio", "soft-window", "stripboxes"][:rigs],
        anchors=dict(list(ANCHORS.items())[:count]),
        yaws={
            "select": [i * step for i in range(size + 1)],
            "audit": [(i + 0.5) * step for i in range(size)],
        },
        margins={"return": 0.01, "window": 0.002, "extinction": 0.04},
        phases=SHIFTS,
    )
    if profile == "p008":
        m["anchors"] = {"oec-p008": P008}
    if profile in ("steep", "n2", "p093"):
        m["anchors"] = {"oec-" + profile: {"steep": STEEP, "n2": N2, "p093": P093}[profile]}
    if profile not in AUDITS:
        from . import optics, search

        m["optics"] = optics.settings(profile)
        m["search"] = search.settings(profile)
        optics.plan(m)  # Validate PSF support on the finest internal image.
    return m


def poses(m):
    for split, yaws in m["yaws"].items():
        for tilt in m["tilts"]:
            for yaw in yaws:
                yield split, yaw, tilt


def exposures(m, name, split, yaw, tilt, confirm=False):
    return [
        flags(
            m,
            name,
            light,
            m["width"],
            m["scan_spp"] * (4 if confirm else 1),
            SCHEMA + "-confirm" if confirm else SCHEMA + "-angle",
            split,
            name,
            yaw,
            tilt,
            g=m["anchors"][name],
            tilt=tilt,
            yaw=yaw,
            grid=m["grid"] // m["width"],
        )
        for light in m["rigs"]
    ]


def plan(m):
    views = len(m["anchors"]) * len(list(poses(m)))
    arcs = views * len(m["rigs"])
    paths = arcs * 6 * m["width"] ** 2 * m["scan_spp"]
    rows = [
        dict(stage="Angular exposures", arcs=arcs, paths=paths),
        dict(stage="Extinction ceiling", arcs=arcs, paths=4 * paths),
    ]
    if m["profile"] not in AUDITS:
        from . import optics, search

        rows.extend(optics.plan(m))
        rows.extend(search.plan(m))
    # Six base grids + at most three denser grids per pose. These costs
    # are in addition to any directional probes performed by analyze.
    return dict(
        stages=rows,
        paths=sum(x["paths"] for x in rows),
        arcs=sum(x["arcs"] for x in rows),
        grids=9 * views,
        probes=views * m["grid"] ** 2 * (1 + 4 + 4 + 16 + 64 + 256),
        views=views,
    )
