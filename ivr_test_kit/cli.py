"""Command line for the lab IVR graph checker."""

from __future__ import annotations

import argparse
import json
import sys

from ivr_test_kit import __version__
from ivr_test_kit.engine import coverage_report, diff_report, lint_report, replay_report, validate_report


def _print(report: dict[str, object]) -> None:
    json.dump(report, sys.stdout, indent=2)
    sys.stdout.write("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ivr_test_kit",
        description="LAB · IVR Test Kit MCP v1. Graph checks only. No telephone calls.",
    )
    parser.add_argument("--version", action="version", version=f"ivr-test-kit {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    validate = sub.add_parser("validate", help="Validate one flow file")
    validate.add_argument("flow_path")

    coverage = sub.add_parser("coverage", help="Write the coverage matrix as JSON")
    coverage.add_argument("flow_path")

    replay = sub.add_parser("replay", help="Replay every path in one flow file")
    replay.add_argument("flow_path")

    diff = sub.add_parser("diff", help="Diff routes in two flow files")
    diff.add_argument("left_path")
    diff.add_argument("right_path")

    lint = sub.add_parser("lint", help="Lint one menu for QA gaps")
    lint.add_argument("flow_path")
    lint.add_argument("--max-depth", type=int, default=None, help="Max steps to a live agent")

    args = parser.parse_args(argv)
    if args.cmd == "validate":
        report = validate_report(args.flow_path)
        _print(report)
        return 0 if report["ok"] else 1
    if args.cmd == "coverage":
        report = coverage_report(args.flow_path)
        _print(report)
        return 0 if report["ok"] else 1
    if args.cmd == "replay":
        report = replay_report(args.flow_path)
        _print(report)
        return 0 if report["ok"] else 1
    if args.cmd == "diff":
        report = diff_report(args.left_path, args.right_path)
        _print(report)
        return int(report["exitCode"])
    if args.cmd == "lint":
        report = lint_report(args.flow_path, args.max_depth)
        _print(report)
        return int(report["exitCode"])
    parser.error(f"unhandled command: {args.cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
