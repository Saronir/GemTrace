"""Read-only monitor. Offline reports have neither requests nor renderer links."""

import json
from pathlib import Path

from ..engine import check
from ..firelab.protocol import ROOT, encode
from .protocol import DEFAULT_OUT, SCHEMA


def document(data, live=False):
    return (
        Path(__file__)
        .with_name("report.html")
        .read_text(encoding="utf8")
        .replace("__LOCAL__", "true" if live else "false")
        .replace("__DATA__", encode(data).replace("<", r"\u003c"))
    )


def current(root=None):
    path = root or ROOT / DEFAULT_OUT
    if (path / "summary.json").is_file():
        data = json.loads((path / "summary.json").read_text())
    elif (
        root is None
        and not (path / "manifest.json").exists()
        and (ROOT / "tools/reference/robustness.json").is_file()
    ):
        data = json.loads((ROOT / "tools/reference/robustness.json").read_text())
        data["example"] = True
    else:
        data = {
            "status": "waiting",
            "protocol": {"schema": SCHEMA, "profile": "pending"},
        }
    check(data["protocol"]["schema"] == SCHEMA, "Expected a robustness result")
    if (path / "progress.json").is_file():
        data["progress"] = json.loads((path / "progress.json").read_text())
    return data
