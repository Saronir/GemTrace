"""A standard-library reader for experiment summaries and self-contained HTML export."""

import json
from pathlib import Path

from .engine import atomic, check

STAGES = {
    "estimators": "estimator_trial",
    "thresholds": "threshold_trial",
    "search": "search_trial",
    "audit": "front_audit",
    "allocation": "allocation_trial",
}

HERE = Path(__file__).resolve().parent


def read(folder, stages):
    result = {}
    for stage in stages:
        path = folder / stage / "summary.json"
        if path.exists():
            obj = json.loads(path.read_text())
            check(obj["protocol"]["stage"] == stage, "Study stage mismatch")
            result[stage] = obj
    check(
        result
        and len({(s["protocol"]["profile"], s["protocol"]["seed"]) for s in result.values()}) == 1,
        "Mixed study profiles or seeds",
    )
    return result


def document(data=None, *, local=False):
    data = data or json.loads((HERE.parent / "reference" / "decisions.json").read_text())
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
    scripts = "\n".join((HERE / "views" / (k + ".js")).read_text() for k in STAGES if k in data)
    return (
        (HERE / "decisions.html")
        .read_text()
        .replace("__SECTIONS__", scripts)
        .replace("__LOCAL__", json.dumps(local))
        .replace("__DATA__", payload)
    )


def publish(folder, data=None):
    if data is None:
        data = read(folder, STAGES)
    atomic(
        folder / "decisions.json",
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n",
    )
    atomic(folder / "decisions.html", document(data))
