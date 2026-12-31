"""Run, resume or check the numerical decision experiments. Use --stage to select one."""

import argparse
from importlib import import_module
from pathlib import Path

from .decision_core import DEFAULT_SEED, Session
from .decision_view import STAGES
from .engine import check


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--stage", choices=["all", *STAGES], default="all")
    cli.add_argument("--binary", type=Path, default=Path("build/gemtrace"))
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--seed", type=int, default=DEFAULT_SEED)
    cli.add_argument("--profile", choices=("smoke", "study", "extended"), default="smoke")
    cli.add_argument("--jobs", type=int, default=4)
    cli.add_argument(
        "--replay",
        action="store_true",
        help="Verify existing records and results without rendering or modifying them",
    )
    args = cli.parse_args()
    if not 1 <= args.jobs <= 256:
        cli.error("Choose 1 to 256 workers")
    if not 0 <= args.seed < 2**31:
        cli.error("Choose a seed in 0..2147483647")
    training = None
    for name, module in STAGES.items():
        dependency = name == "search" and args.stage == "audit"
        if args.stage not in (name, "all") and not dependency:
            continue
        study = import_module("." + module, __package__)
        with Session(
            args.output,
            name,
            args.profile,
            args.seed,
            args.binary,
            args.jobs,
            study.SETTINGS[args.profile],
            args.replay or dependency,
        ) as s:
            result = study.run(s, training) if name == "audit" else study.run(s)
            if name == "search":
                training = result
            check(result["counts"]["unique"] > 0, "No native records")
    if not args.replay:
        from .decision_view import publish

        publish(args.output)


if __name__ == "__main__":
    main()
