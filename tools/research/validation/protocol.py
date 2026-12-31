"""Frozen work plans. The directional panel uses the existing certification rules."""

from ..certification import protocol as cert
from ..engine import VERSION, check

SCHEMA = "validation-1"
PROFILES = ("smoke", "pilot", "work", "camera")
DEFAULT_OUT = "results/validation-work"
ANCHORS = {
    "oec-p008": cert.P008,
    **{key: cert.ANCHORS[key] for key in ("oec-5375", "oec-n2", "round-40")},
}


def manifest(profile, master, binary, measurements=()):
    check(
        profile in PROFILES and type(master) is int and 0 < master < 2**52,
        "Choose a valid validation profile and an integer seed from 1 to 2^52−1",
    )
    from . import physical

    m = dict(
        schema=SCHEMA,
        version=VERSION,
        profile=profile,
        master=master,
        binary=binary,
        anchors=ANCHORS,
        field=30.0,
        blur=60.0,
        physical=physical.settings(profile, measurements),
    )
    if profile != "camera":
        from . import adaptive, tolerance, temporal

        for stage in (adaptive, tolerance, temporal):
            m[stage.__name__.split(".")[-1]] = stage.settings(profile)
        # Keep the complete angles, phases and acquisition settings of the audit.
        cm = cert.manifest("p008" if profile == "work" else profile, master, binary)
        for key in (
            "width",
            "grid",
            "scan_spp",
            "tilts",
            "yaws",
            "rigs",
            "phases",
            "limits",
            "margins",
        ):
            m[key] = cm[key]
    return m


def plan(m):
    from . import physical

    rows = []
    info = dict(views=0, grids=0, probes=0)
    if m["profile"] != "camera":
        from . import adaptive, tolerance, temporal

        panel = cert.plan(dict(m, profile="p008", anchors={"oec-p008": cert.P008}))
        rows.extend(panel["stages"])
        info.update({k: panel[k] for k in info})
        for stage in (adaptive, tolerance, temporal):
            rows.extend(stage.plan(m))
    rows.extend(physical.plan(m))
    return dict(
        stages=rows,
        paths=sum(r["paths"] for r in rows),
        arcs=sum(r["arcs"] for r in rows),
        **info
    )
