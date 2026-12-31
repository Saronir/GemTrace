"""Shared inventories for studies combining direction grids and spectral captures."""

from ..engine import check
from ..firelab.capture import Store


class Experiment(Store):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.grids = set()


def check_inventory(db, t):
    check(
        len(t.get("probes", ())) == len(db.grids) <= db.total["grids"]
        and sum(r["density"] ** 2 for r in t.get("probes", ())) <= db.total["probes"],
        "Direction counts exceed plan or duplicate grids",
    )
    check(
        len(db.index) <= db.total["arcs"]
        and sum(r["paths"] for r in db.index.values()) <= db.total["paths"],
        "Over budget",
    )
    check(
        {f.name for f in (db.root / "directions").glob("*.json")}
        == {k + ".json" for k in db.grids},
        "Direction inventory mismatch",
    )
    check(
        {
            p.relative_to(db.root / "raw").as_posix()
            for p in (db.root / "raw").rglob("*.json.gz")
        }
        == {k[:2] + "/" + k + ".json.gz" for k in db.index},
        "Capture inventory mismatch",
    )
