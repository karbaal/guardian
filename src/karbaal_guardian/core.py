# SPDX-License-Identifier: GPL-3.0-or-later
"""Battery observations and source-independent interpretation."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from math import isfinite


class Capability(StrEnum):
    SUPPORTED = "Supported"
    UNSUPPORTED = "Unsupported"
    UNAVAILABLE = "Unavailable"
    UNKNOWN = "Unknown"
    CONFLICTING = "Conflicting"


class Source(StrEnum):
    SYSFS = "Sysfs"
    UPOWER = "UPower"
    UDEV = "udev"
    CALCULATED = "Calculated"
    SIMULATED = "Simulated"


Value = float | int | str | bool


@dataclass(frozen=True)
class Thresholds:
    start: int | None = None
    end: int | None = None
    start_support: bool | None = None
    end_support: bool | None = None
    enabled: bool | None = None
    unavailable: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Battery:
    name: str
    measurements: Mapping[str, Value] = field(default_factory=dict)
    thresholds: Thresholds = Thresholds()


@dataclass(frozen=True)
class Observation:
    source: Source
    batteries: tuple[Battery, ...] = ()
    external_power: bool | None = None
    issue: str | None = None


@dataclass(frozen=True)
class Report:
    observed_at: datetime
    batteries: Mapping[str, Mapping[Source, Battery]]
    external_power: bool | None
    external_power_source: Source | None
    issues: Mapping[Source, str]
    external_conflicting: bool = False


def number(value: object, maximum: float | None = None) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not isfinite(value) or value < 0 or (maximum is not None and value > maximum):
        return None
    return float(value)


def integer(value: object, maximum: int | None = None) -> int | None:
    if type(value) is int and value >= 0 and (maximum is None or value <= maximum):
        return value
    return None


def measurements(batteries: Mapping[Source, Battery]) -> dict[str, tuple[Value, Source]]:
    result: dict[str, tuple[Value, Source]] = {}
    for source in (Source.SIMULATED, Source.UPOWER, Source.SYSFS):
        if battery := batteries.get(source):
            for name, value in battery.measurements.items():
                result.setdefault(name, (value, source))
    for source in (Source.UPOWER, Source.SYSFS):
        if battery := batteries.get(source):
            for unit in ("Wh", "Ah"):
                full = number(battery.measurements.get(f"full_{unit}"))
                design = number(battery.measurements.get(f"design_{unit}"))
                if full is not None and design:
                    result["health"] = (100 * full / design, Source.CALCULATED)
                    return result
    return result


def display_measurements(batteries: Mapping[Source, Battery]) -> dict[str, tuple[Value, Source]]:
    values = measurements(batteries)
    if Source.SIMULATED in batteries or (kernel := batteries.get(Source.SYSFS)) is None:
        return values
    # The kernel is read after UPower. During an AC transition, avoid displaying
    # a cached UPower power value alongside a different kernel charging state.
    state = kernel.measurements.get("state")
    if (
        state in ("Charging", "Discharging", "Not charging", "Full")
        and state != values.get("state", (None, None))[0]
    ):
        assert isinstance(state, str)
        values["state"] = state, Source.SYSFS
        values.pop("power_W", None)
        if (power := number(kernel.measurements.get("power_W"))) is not None:
            values["power_W"] = power, Source.SYSFS
    return values


def capability(
    batteries: Mapping[Source, Battery], bound: str, issues: Mapping[Source, str]
) -> Capability:
    assert bound in ("start", "end")
    evidence = [
        getattr(battery.thresholds, f"{bound}_support")
        for source, battery in batteries.items()
        if source in (Source.SYSFS, Source.UPOWER)
    ]
    if True in evidence and False in evidence:
        return Capability.CONFLICTING
    if True in evidence:
        return Capability.SUPPORTED
    if False in evidence:
        return Capability.UNSUPPORTED
    if any(bound in battery.thresholds.unavailable for battery in batteries.values()) or any(
        source in issues for source in (Source.SYSFS, Source.UPOWER)
    ):
        return Capability.UNAVAILABLE
    return Capability.UNKNOWN


def threshold_conflict(batteries: Mapping[Source, Battery]) -> bool:
    return any(
        len(
            {
                value
                for battery in batteries.values()
                if (value := getattr(battery.thresholds, bound)) is not None
            }
        )
        > 1
        for bound in ("start", "end")
    )
