# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from karbaal_guardian.fedora import BUS_NAME, DEVICE, PROPERTIES, ROOT, GioUPower
from karbaal_guardian.hardware import UPower


def test_gio_upower_uses_read_only_methods(monkeypatch):
    pytest.importorskip("gi")
    from gi.repository import Gio, GLib

    path = f"{ROOT}/devices/battery_BAT0"
    calls = []

    class Bus:
        def call_sync(self, destination, object_path, interface, method, parameters, *_):
            assert destination == BUS_NAME
            calls.append((object_path, interface, method))
            if method == "EnumerateDevices":
                assert parameters is None
                return GLib.Variant("(ao)", ([path],))
            assert method == "GetAll"
            assert parameters.unpack() == (DEVICE,)
            return GLib.Variant(
                "(a{sv})",
                (
                    {
                        "Type": GLib.Variant("u", 2),
                        "IsPresent": GLib.Variant("b", True),
                        "PowerSupply": GLib.Variant("b", True),
                        "NativePath": GLib.Variant("s", "BAT0"),
                        "Percentage": GLib.Variant("d", 32.5),
                    },
                ),
            )

    monkeypatch.setattr(Gio, "bus_get_sync", lambda *_: Bus())
    (battery,) = UPower(GioUPower()).read().batteries
    assert battery.measurements["percentage"] == 32.5
    assert calls == [(ROOT, BUS_NAME, "EnumerateDevices"), (path, PROPERTIES, "GetAll")]
