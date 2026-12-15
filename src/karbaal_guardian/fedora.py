# SPDX-License-Identifier: GPL-3.0-or-later
"""Fedora's composition of Linux power sources."""

import logging
from collections.abc import Mapping
from pathlib import Path

from .core import Source
from .hardware import HardwareAdapter, Sysfs, Udev, UPower

LOG = logging.getLogger(__name__)
BUS_NAME = "org.freedesktop.UPower"
ROOT = "/org/freedesktop/UPower"
DEVICE = f"{BUS_NAME}.Device"
PROPERTIES = "org.freedesktop.DBus.Properties"


class GioUPower:
    def devices(self) -> list[Mapping[str, object]]:
        try:
            from gi.repository import Gio, GLib
        except ImportError as exc:
            raise OSError("Gio is unavailable") from exc

        try:
            bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            paths = bus.call_sync(
                BUS_NAME,
                ROOT,
                BUS_NAME,
                "EnumerateDevices",
                None,
                GLib.VariantType.new("(ao)"),
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            ).unpack()[0]
        except GLib.Error as exc:
            raise OSError("UPower is unavailable") from exc

        devices: list[Mapping[str, object]] = []
        for path in paths:
            try:
                properties = bus.call_sync(
                    BUS_NAME,
                    path,
                    PROPERTIES,
                    "GetAll",
                    GLib.Variant("(s)", (DEVICE,)),
                    GLib.VariantType.new("(a{sv})"),
                    Gio.DBusCallFlags.NONE,
                    1500,
                    None,
                ).unpack()[0]
                devices.append(properties)
            except GLib.Error:
                LOG.debug("upower_device_unavailable", extra={"source": Source.UPOWER})
                devices.append({})
        return devices


class Fedora:
    def __init__(self, root: Path = Path("/sys/class/power_supply")) -> None:
        self.root = root

    def adapters(self) -> tuple[HardwareAdapter, ...]:
        return UPower(GioUPower()), Sysfs(self.root), Udev(self._udev_limit, self.root)

    @staticmethod
    def _udev_limit(path: Path) -> str | None:
        try:
            import pyudev
        except ImportError as exc:
            raise OSError("pyudev is unavailable") from exc
        device = pyudev.Devices.from_sys_path(pyudev.Context(), str(path.resolve()))
        return device.properties.get("CHARGE_LIMIT")
