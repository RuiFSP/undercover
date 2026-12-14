"""Run the UnderCover Agent from the command line."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from agent import harness


def positive_cap(value: str) -> int:
    """Parse a run cap of at least one."""
    try:
        number = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("cap must be an integer") from error
    if number < 1:
        raise argparse.ArgumentTypeError("cap must be at least 1")
    return number


def parse_args(arguments: Sequence[str]) -> argparse.Namespace:
    """Parse the command line arguments."""
    parser = argparse.ArgumentParser(prog="uv run -m agent")
    parser.add_argument("claim_id", nargs="?", help="Work one named claim.")
    parser.add_argument("--cap", type=positive_cap, help="Cap the run at N claims.")
    args = parser.parse_args(list(arguments))
    if args.cap is not None and args.claim_id is not None:
        parser.error("Use either --cap or a claim id, not both.")
    return args


def main(arguments: Sequence[str] | None = None) -> int:
    """Run the agent and print its per-claim lines and summary."""
    raw_args = sys.argv[1:] if arguments is None else arguments
    args = parse_args(raw_args)
    result = harness.run_queue(claim_id=args.claim_id, cap=args.cap)
    if result is None:
        print("No waiting claims.")
        return 0
    for line in result.lines:
        print(line)
    print(result.summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
