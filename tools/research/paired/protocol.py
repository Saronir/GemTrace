"""The two locked N2 geometries and the v0.29 measurement protocol."""

from ..engine import VERSION, check
from ..certification.protocol import N2, STEEP

SCHEMA = "paired-1"
PROFILES = ("smoke", "pilot", "overnight")
DEFAULT_OUT = "results/paired-overnight"
ANCHORS = {"oec-steep": STEEP, "oec-n2": N2}


def stages():
    # Pooling and transport share the same captures. Run movies last, so
    # interim reports can show decision results before the long movie pass.
    from . import decision, fire, movie

    return (fire, decision, movie)


def manifest(profile, master, binary):
    check(
        profile in PROFILES and type(master) is int and 0 < master < 2**52,
        "Use a known profile and an integer seed in [1, 2^52)",
    )
    m = dict(
        schema=SCHEMA,
        version=VERSION,
        profile=profile,
        master=master,
        binary=binary,
        field=30.0,
        blur=60.0,
        anchors=ANCHORS.copy(),
    )
    for stage in stages():
        m[stage.__name__.split(".")[-1]] = stage.settings(profile)
    return m


def plan(m):
    rows = [row for stage in stages() for row in stage.plan(m)]
    return dict(
        stages=rows,
        **{
            k: sum(row.get(k, 0) for row in rows)
            for k in ("arcs", "paths", "grids", "probes")
        }
    )
