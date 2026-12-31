"""Serve a fixed scintillation sweep directory or produce an offline report."""

import json
from pathlib import Path

from ..engine import check
from ..firelab.protocol import ROOT, encode


def document(data, live=False):
    return (
        Path(__file__)
        .with_name("report.html")
        .read_text(encoding="utf8")
        .replace("__LOCAL__", "true" if live else "false")
        .replace("__DATA__", encode(data).replace("<", r"\u003c"))
    )


def current(root=None):
    """Keep the saved example separate from configured worker results."""
    from .protocol import DEFAULT_OUT, SCHEMA

    path = Path(root) if root is not None else ROOT / DEFAULT_OUT
    reference = ROOT / "tools/reference/scintillation.json"
    summary = path / "summary.json"
    progress = path / "progress.json"
    if summary.is_file():
        data = json.loads(summary.read_text(encoding="utf8"))
    elif (
        path.resolve() == (ROOT / DEFAULT_OUT).resolve()
        and not any(p.is_file() for p in (progress, path / "manifest.json"))
        and reference.is_file()
    ):
        data = json.loads(reference.read_text(encoding="utf8"))
        data["example"] = True
    else:
        data = {"status": "waiting", "protocol": {"schema": SCHEMA, "profile": "pending"}}
    check(data["protocol"]["schema"] == SCHEMA, "Expected a scintillation study")
    if not data.get("example") and progress.is_file():
        data["progress"] = json.loads(progress.read_text(encoding="utf8"))
    return data
