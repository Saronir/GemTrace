"""Reuse the adaptive directional experiment with only the P008 anchor."""

from ..certification import directions

TABLES = directions.TABLES
RAW = directions.RAW


def run(db, t, publish):
    for split in ("select", "audit"):
        directions.audit_split(db, t, "oec-p008", split)
        publish()


def validate(m, t):
    panel = dict(m, anchors={"oec-p008": m["anchors"]["oec-p008"]})
    directions.validate(panel, t)
