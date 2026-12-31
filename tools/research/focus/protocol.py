"""Frozen settings shared by all four focused questions."""

from ..engine import VERSION, check
from ..certification import protocol as cert

SCHEMA = "focus-1"
PROFILES = ("smoke", "pilot", "work")
DEFAULT_OUT = "results/focus-work"
ANCHORS = {
    "oec-steep": cert.STEEP,
    "oec-n2": cert.N2,
    "oec-5375": cert.ANCHORS["oec-5375"],
    "oec-p093": cert.P093,
    "oec-p008": cert.P008,
    "oec-guard22": (
        0.4826435225,
        40.0186142221,
        39.0190889881,
        0.0406213651,
        0.5349781077,
        0.0286900234,
    ),
}


def stages():
    # The fourth study reuses unmodified spectral captures from transport.
    from . import transport, influence, cuts, detector

    return (transport, influence, cuts, detector)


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
        anchors=ANCHORS,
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
