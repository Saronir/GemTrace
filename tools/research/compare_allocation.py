"""Verify two independent allocation runs and export them together for the Decisions page."""

import argparse
from pathlib import Path

from .allocation_trial import SETTINGS, run
from .decision_core import Session
from .decision_view import STAGES, publish, read
from .engine import check


def combine(data, repeat):
    a = data["allocation"]["protocol"]
    b = repeat["protocol"]
    check(a["seed"] != b["seed"], "Independent replication requires a different seed")
    check({**a, "seed": b["seed"]} == b, "Only the seed can change between allocation runs")
    return {**data, "allocation": {**data["allocation"], "replication": repeat}}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--primary", type=Path, required=True)
    cli.add_argument("--repeat", type=Path, required=True)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    check(
        args.output.resolve() not in (args.primary.resolve(), args.repeat.resolve()),
        "Export to a separate directory",
    )
    data = read(args.primary, STAGES)
    repeat = read(args.repeat, ["allocation"])["allocation"]
    combined = combine(data, repeat)
    for root, result in [(args.primary, data["allocation"]), (args.repeat, repeat)]:
        cfg = result["protocol"]
        with Session(
            root,
            "allocation",
            cfg["profile"],
            cfg["seed"],
            None,
            4,
            SETTINGS[cfg["profile"]],
            replay=True,
        ) as session:
            run(session)
    publish(args.output, combined)


if __name__ == "__main__":
    main()
