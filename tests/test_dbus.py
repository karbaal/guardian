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


@pytest.mark.parametrize(
    ("authorized", "challenge", "details", "caller_uid", "error"),
    [
        (False, False, {}, 1000, "AuthorizationDenied"),
        (False, False, {"polkit.dismissed": "true"}, 1000, "AuthenticationCancelled"),
        (False, True, {}, 1000, "AuthenticationAgentUnavailable"),
        (True, False, {}, 1001, "Error"),
        (True, False, {}, 1000, None),
    ],
)
def test_charging_authorizes_original_bus_caller(
    monkeypatch, authorized, challenge, details, caller_uid, error
):
    pytest.importorskip("gi")
    from gi.repository import GLib

    from karbaal_guardian.charge_bus import ACTION, CHARGE_BUS, POLKIT, ChargeBus

    requests = []
    writes = []
    replies = []
    sender = ":1.37"

    class Bus:
        def call(self, destination, _path, _interface, method, parameters, *args):
            assert (destination, method) == (POLKIT, "CheckAuthorization")
            requests.append(parameters.unpack())
            callback, data = args[-2:]
            self.authorization_callback = (callback, data)

        def call_finish(self, _result):
            return GLib.Variant("((bba{ss}))", ((authorized, challenge, details),))

    class Invocation:
        def return_dbus_error(self, name, _message):
            replies.append(name)

        def return_value(self, value):
            assert value.unpack() == ()
            replies.append(None)

    class Mechanism:
        def apply(self, uid, maximum):
            writes.append((uid, maximum))

    uids = iter((1000, caller_uid))

    def sender_uid(name):
        assert name == sender
        return next(uids)

    bus = Bus()
    service = ChargeBus.__new__(ChargeBus)
    service.bus = bus
    service.mechanism = Mechanism()
    service.pending = False
    monkeypatch.setattr(service, "_sender_uid", sender_uid)
    service.handle(bus, sender, None, None, "Apply", GLib.Variant("(u)", (100,)), Invocation())
    assert requests == [(("system-bus-name", {"name": sender}), ACTION, {}, 1, "")]
    assert service.pending and not writes
    callback, data = bus.authorization_callback
    callback(bus, None, data)
    assert not service.pending
    assert replies == [f"{CHARGE_BUS}.{error}" if error else None]
    assert writes == ([] if error else [(1000, 100)])
