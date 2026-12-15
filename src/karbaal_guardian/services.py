# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared snapshot collection."""

from datetime import UTC, datetime
from typing import Protocol

from .core import Battery, Report, Source
from .hardware import HardwareAdapter


class Platform(Protocol):
    def adapters(self) -> tuple[HardwareAdapter, ...]: ...


class Monitor:
    def __init__(self, platform: Platform) -> None:
        self.adapters = platform.adapters()

    def snapshot(self) -> Report:
        observations = {item.source: item for item in (adapter.read() for adapter in self.adapters)}
        batteries: dict[str, dict[Source, Battery]] = {}
        issues = {}
        external = None
        external_source = None
        reported_external = set()
        for source in (Source.UPOWER, Source.SYSFS, Source.UDEV):
            if (item := observations.get(source)) is None:
                continue
            if item.issue:
                issues[source] = item.issue
            if item.external_power is not None:
                reported_external.add(item.external_power)
                if external is None:
                    external = item.external_power
                    external_source = source
            for battery in item.batteries:
                if source != Source.UDEV or battery.name in batteries:
                    batteries.setdefault(battery.name, {})[source] = battery
        return Report(
            datetime.now(UTC),
            batteries,
            external,
            external_source,
            issues,
            external_conflicting=len(reported_external) > 1,
        )
