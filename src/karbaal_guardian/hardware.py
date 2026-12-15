# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only Linux power supply and UPower adapters."""

import logging
import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Protocol

from .core import Battery, Observation, Source, Thresholds, Value, integer, number

LOG = logging.getLogger(__name__)

STATES = {
    1: "Charging",
    2: "Discharging",
    3: "Empty",
    4: "Full",
    5: "Pending charge",
    6: "Pending discharge",
}
SYSFS_STATES = {state.lower(): state for state in STATES.values()} | {
    "fully charged": "Full",
    "not charging": "Not charging",
}
SYSFS_VALUES = {
    "capacity": ("percentage", 1),
    "energy_now": ("energy_Wh", 1_000_000),
    "energy_full": ("full_Wh", 1_000_000),
    "energy_full_design": ("design_Wh", 1_000_000),
    "charge_full": ("full_Ah", 1_000_000),
    "charge_full_design": ("design_Ah", 1_000_000),
    "power_now": ("power_W", 1_000_000),
    "cycle_count": ("cycles", 1),
}
UPOWER_VALUES = {
    "Percentage": "percentage",
    "Energy": "energy_Wh",
    "EnergyFull": "full_Wh",
    "EnergyFullDesign": "design_Wh",
    "EnergyRate": "power_W",
    "ChargeCycles": "cycles",
}


class HardwareAdapter(Protocol):
    def read(self) -> Observation: ...


class UPowerTransport(Protocol):
    def devices(self) -> list[Mapping[str, object]]: ...


def _text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError):
        LOG.warning("sysfs_attribute_unreadable", extra={"attribute": path.name})
        raise


def _integer(path: Path) -> int | None:
    raw = _text(path)
    try:
        return int(raw) if raw is not None else None
    except ValueError:
        LOG.warning("sysfs_attribute_invalid", extra={"attribute": path.name})
        return None


class Sysfs:
    def __init__(self, root: Path = Path("/sys/class/power_supply")) -> None:
        self.root = root

    def read(self) -> Observation:
        batteries: list[Battery] = []
        online: list[bool | None] = []
        issue = None
        try:
            paths = sorted(self.root.iterdir())
        except OSError:
            return Observation(Source.SYSFS, issue="Power supply directory unavailable")
        for path in paths:
            try:
                kind = _text(path / "type")
                if kind == "Battery":
                    if _integer(path / "present") != 0 and _text(path / "scope") != "Device":
                        batteries.append(self._battery(path))
                elif kind == "Mains" or (kind and kind.startswith("USB")):
                    if _text(path / "scope") == "Device":
                        continue
                    value = _integer(path / "online")
                    online.append(bool(value) if value in (0, 1) else None)
            except (OSError, UnicodeError):
                issue = "Some power supply properties are inaccessible"
        external = True if True in online else (False if online and None not in online else None)
        return Observation(Source.SYSFS, tuple(batteries), external, issue)

    def _battery(self, path: Path) -> Battery:
        values: dict[str, Value] = {}
        for attribute, (name, scale) in SYSFS_VALUES.items():
            try:
                raw = _integer(path / attribute)
            except (OSError, UnicodeError):
                continue
            if name == "power_W" and raw is not None:
                raw = abs(raw)
            if (value := integer(raw, 100 if name == "percentage" else None)) is not None:
                values[name] = value if scale == 1 else value / scale
        try:
            if state := SYSFS_STATES.get((_text(path / "status") or "").lower()):
                values["state"] = state
        except (OSError, UnicodeError):
            pass  # The failed read is logged by the reader.
        unavailable = set()
        limits: dict[str, int | None] = {}
        support: dict[str, bool | None] = {}
        for bound in ("start", "end"):
            try:
                limit_text = _text(path / f"charge_control_{bound}_threshold")
            except (OSError, UnicodeError):
                unavailable.add(bound)
                limit_text = None
            support[bound] = True if limit_text is not None else None
            limits[bound] = (
                integer(int(limit_text), 100)
                if limit_text and limit_text.isascii() and limit_text.isdecimal()
                else None
            )
        return Battery(
            path.name,
            values,
            Thresholds(
                limits["start"],
                limits["end"],
                support["start"],
                support["end"],
                unavailable=frozenset(unavailable),
            ),
        )


def udev_thresholds(raw: str) -> Thresholds | None:
    fields = raw.split(",")
    if len(fields) != 2:
        return None
    values: list[int | None] = []
    for field in fields:
        if field == "_":
            values.append(None)
        elif 1 <= len(field) <= 3 and field.isascii() and field.isdecimal() and int(field) <= 100:
            values.append(int(field))
        else:
            return None
    return Thresholds(values[0], values[1])


class Udev:
    def __init__(self, lookup: Callable[[Path], str | None], root: Path) -> None:
        self.lookup = lookup
        self.root = root

    def read(self) -> Observation:
        batteries = []
        issue = None
        try:
            paths = sorted(self.root.iterdir())
        except OSError:
            return Observation(Source.UDEV, issue="Device metadata unavailable")
        for path in paths:
            try:
                if raw := self.lookup(path):
                    if thresholds := udev_thresholds(raw):
                        batteries.append(Battery(path.name, thresholds=thresholds))
                    else:
                        issue = "Invalid udev charge limit metadata"
            except (OSError, ValueError):
                issue = "Some udev metadata is inaccessible"
        return Observation(Source.UDEV, tuple(batteries), issue=issue)


class UPower:
    def __init__(self, transport: UPowerTransport) -> None:
        self.transport = transport

    def read(self) -> Observation:
        try:
            devices = self.transport.devices()
        except OSError:
            return Observation(Source.UPOWER, issue="Service unavailable")
        batteries = []
        online = []
        issue = None
        for properties in devices:
            if not properties:
                issue = "Some UPower devices are inaccessible"
                continue
            if properties.get("Type") == 1:
                online.append(properties.get("Online"))
            if (
                properties.get("Type") == 2
                and properties.get("IsPresent") is True
                and properties.get("PowerSupply") is True
            ):
                if battery := self._battery(properties):
                    batteries.append(battery)
        external = (
            True
            if True in online
            else (False if online and all(value is False for value in online) else None)
        )
        return Observation(Source.UPOWER, tuple(batteries), external, issue)

    @staticmethod
    def _battery(properties: Mapping[str, object]) -> Battery | None:
        native = properties.get("NativePath")
        if not isinstance(native, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", native):
            return None
        values: dict[str, Value] = {}
        state = STATES.get(integer(properties.get("State")) or 0)
        if state is not None:
            values["state"] = state
        for key, name in UPOWER_VALUES.items():
            raw = properties.get(key)
            if key == "EnergyRate" and isinstance(raw, (int, float)) and not isinstance(raw, bool):
                raw = abs(raw)
            value = (
                integer(raw)
                if key == "ChargeCycles"
                else number(raw, 100 if key == "Percentage" else None)
            )
            # UPower uses zero for unavailable full and design measurements.
            if value is not None and (key not in ("EnergyFull", "EnergyFullDesign") or value > 0):
                values[name] = value
        support = properties.get("ChargeThresholdSupported")
        mask = integer(properties.get("ChargeThresholdSettingsSupported"))
        start = bool(mask & 1) if mask is not None else (False if support is False else None)
        end = bool(mask & 2) if mask is not None else (False if support is False else None)
        enabled = properties.get("ChargeThresholdEnabled")
        return Battery(
            native,
            values,
            Thresholds(
                integer(properties.get("ChargeStartThreshold"), 100),
                integer(properties.get("ChargeEndThreshold"), 100),
                start,
                end,
                enabled if isinstance(enabled, bool) else None,
            ),
        )
