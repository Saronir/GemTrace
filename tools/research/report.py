"""Offline and local study reader. No dependencies beyond the Python standard library."""

import json
from pathlib import Path


def document(path=None):
    here = Path(__file__).resolve().parent
    doc = (here / "report.html").read_text(encoding="utf-8")
    data = json.loads((path or here.parent / "reference" / "research.json").read_text(encoding="utf-8"))
    return doc.replace(
        "__PAYLOAD__", json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    )
