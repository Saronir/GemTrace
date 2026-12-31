"""Local and standalone work reports. Never accept a user-supplied file path over HTTP."""

import json
from pathlib import Path

from ..engine import check
from ..firelab.protocol import encode, ROOT
from ..panel import panel
from .protocol import SCHEMA, DEFAULT_OUT


def document(data, live=False):
    return (
        panel(Path(__file__).with_name("report.html"), x_decimals=5)
        .replace(
            "__EVIDENCE__",
            (ROOT / "tools/reference/evidence28.json")
            .read_text()
            .replace("<", r"\u003c"),
        )
        .replace("__LOCAL__", "true" if live else "false")
        .replace("__DATA__", encode(data).replace("<", r"\u003c"))
    )


def current(root=None, sample=None):
    check(sample in (None, "smoke"), "Unknown paired reference")
    path = Path(root) if root is not None else ROOT / DEFAULT_OUT
    summary = path / "summary.json"
    if (
        sample is None
        and path.resolve() == (ROOT / DEFAULT_OUT).resolve()
        and not any(
            (path / f).is_file()
            for f in ("summary.json", "manifest.json", "progress.json")
        )
    ):
        sample = "smoke"
    if sample:
        name = "paired.json"
        data = json.loads((ROOT / "tools/reference" / name).read_bytes())
        data["example"] = sample
        return data
    data = (
        json.loads(summary.read_bytes())
        if summary.is_file()
        else dict(status="waiting", protocol=dict(schema=SCHEMA, profile="pending"))
    )
    check(data["protocol"]["schema"] == SCHEMA, "Wrong paired results")
    if (path / "progress.json").is_file():
        data["progress"] = json.loads((path / "progress.json").read_bytes())
    return data
