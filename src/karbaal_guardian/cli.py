# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless command line entry point."""

import argparse
from collections.abc import Sequence

from .build_info import running_build, version_diagnostics
from .fedora import Fedora
from .presentation import external, metric_rows, threshold_rows
from .services import Monitor


def main(argv: Sequence[str] | None = None, *, monitor: Monitor | None = None) -> int:
    parser = argparse.ArgumentParser(prog="guardian", description="Read Fedora battery status")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Show battery and external power status")
    commands.add_parser("diagnose", help="Show observations and source availability")
    for group, command in (("battery", "info"), ("charge", "status")):
        commands.add_parser(group).add_subparsers(dest="subcommand", required=True).add_parser(
            command
        )
    parser.add_argument(
        "--version",
        action="version",
        version=f"Guardian {running_build().summary()}",
        help="Show the running Guardian build",
    )
    args = parser.parse_args(argv)
    if args.command == "diagnose":
        print(version_diagnostics(running_build()))
    report = (monitor or Monitor(Fedora())).snapshot()
    print(f"Observed at {report.observed_at.isoformat(timespec='seconds')}")
    if args.command in ("status", "diagnose"):
        print(f"External power: {external(report)}")
    if not report.batteries:
        print(
            "No system battery detected." if not report.issues else "Battery readings unavailable."
        )
    for name, battery in report.batteries.items():
        print(f"\n{name}")
        if args.command in ("status", "battery", "diagnose"):
            for label, value in metric_rows(battery, summary=args.command == "status"):
                print(f"  {label}: {value}")
        if args.command in ("charge", "diagnose"):
            for label, value in threshold_rows(battery, report):
                print(f"  {label}: {value}")
    for source, issue in report.issues.items():
        print(f"{source}: {issue}")
    return int(not report.batteries and report.external_power is None and bool(report.issues))


if __name__ == "__main__":
    raise SystemExit(main())
