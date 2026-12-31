"""Read-only certification monitor and portable, self-contained result document."""

import json
from pathlib import Path

from ..engine import check
from ..firelab.protocol import ROOT, encode
from ..panel import panel
from .protocol import DEFAULT_OUT, SCHEMA

SAMPLES = {"steep": "steep.json", "p008": "p008.json", "smoke": "certification.json", "audit": "n2-5375.json"}


def document(data, live=False):
    return (
        panel(Path(__file__).with_name("report.html"))
        .replace("__LOCAL__", "true" if live else "false")
        .replace("__DATA__", encode(data).replace("<", r"\u003c"))
    )


def current(root=None, sample=None):
    """Serve only the configured directory or an explicit, fixed reference."""
    check(sample is None or sample in SAMPLES, "Unknown certification sample")
    path = Path(root) if root is not None else ROOT / DEFAULT_OUT
    reference = ROOT / "tools/reference"
    summary = path / "summary.json"
    progress = path / "progress.json"
    if (
        sample is None
        and path.resolve() == (ROOT / DEFAULT_OUT).resolve()
        and not any(p.is_file() for p in (summary, progress, path / "manifest.json"))
        and (reference / SAMPLES["smoke"]).is_file()
    ):
        sample = "smoke"
    if sample:
        data = json.loads((reference / SAMPLES[sample]).read_text(encoding="utf8"))
        data["example"] = sample
    elif summary.is_file():
        data = json.loads(summary.read_text(encoding="utf8"))
    else:
        data = {
            "status": "waiting",
            "protocol": {"schema": SCHEMA, "profile": "pending"},
        }
    check(data["protocol"]["schema"] == SCHEMA, "Expected a certification study")
    if sample is None and progress.is_file():
        data["progress"] = json.loads(progress.read_text(encoding="utf8"))
    return data
