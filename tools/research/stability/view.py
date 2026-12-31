"""Portable report and read-only local viewer. Requires only the standard library."""

import json
from pathlib import Path

from ..engine import check
from .protocol import DEFAULT_OUT, ROOT, SCHEMA, encode

HERE = Path(__file__).resolve().parent


def document(data, live=False):
    return (
        (HERE / "report.html")
        .read_text(encoding="utf8")
        .replace("__LOCAL__", "true" if live else "false")
        .replace("__DATA__", encode(data).replace("<", r"\u003c"))
    )


def current(root=None):
    path = root or ROOT / DEFAULT_OUT
    if (path / "summary.json").is_file():
        data = json.loads((path / "summary.json").read_text())
    elif root is not None or (path / "manifest.json").exists():
        data = dict(status="waiting", protocol={"schema": SCHEMA, "profile": "pending"})
    else:
        data = json.loads((ROOT / "tools/reference/stability.json").read_text())
        data["example"] = True
    check(data["protocol"]["schema"] == SCHEMA, "Expected a stability result")
    if (path / "progress.json").is_file():
        data["progress"] = json.loads((path / "progress.json").read_text())
    return data
