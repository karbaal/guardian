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
    ("method", "authorized", "challenge", "details", "caller_uid", "session", "error"),
    [
        ("Apply", False, False, {}, 1000, "", "AuthorizationDenied"),
        ("Apply", False, False, {}, 1000, "remote", "UnsupportedSession"),
        (
            "Apply",
            False,
            False,
            {"polkit.dismissed": "true"},
            1000,
            "",
            "AuthenticationCancelled",
        ),
        ("Apply", False, True, {}, 1000, "", "AuthenticationAgentUnavailable"),
        ("ApplyNonInteractive", False, True, {}, 1000, "", "AuthenticationRequired"),
        ("Apply", True, False, {}, 1001, "", "Error"),
        ("Apply", True, False, {}, 1000, "remote", None),
        ("ApplyNonInteractive", True, False, {}, 1000, "", None),
    ],
)
def test_charging_authorizes_original_bus_caller(
    monkeypatch, method, authorized, challenge, details, caller_uid, session, error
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
    monkeypatch.setattr(service, "_denied_session", lambda *_: session)
    service.handle(bus, sender, None, None, method, GLib.Variant("(u)", (100,)), Invocation())
    assert requests == [
        (("system-bus-name", {"name": sender}), ACTION, {}, int(method == "Apply"), "")
    ]
    assert service.pending and not writes
    callback, data = bus.authorization_callback
    callback(bus, None, data)
    assert not service.pending
    assert replies == [f"{CHARGE_BUS}.{error}" if error else None]
    assert writes == ([] if error else [(1000, 100)])


@pytest.mark.parametrize(
    ("direct", "remote", "seat", "active", "diagnostic"),
    [
        (True, False, "seat0", True, ""),
        (True, False, "seat0", False, "inactive"),
        (True, False, "", True, "without a local seat"),
        (False, True, "", True, "remote"),
        (False, False, "seat0", True, ""),
    ],
)
def test_classifies_denied_session_from_bus_credentials(direct, remote, seat, active, diagnostic):
    pytest.importorskip("gi")
    from gi.repository import Gio, GLib

    from karbaal_guardian.charge_bus import LOGIND, ChargeBus

    class Bus:
        def call_sync(self, _destination, path, _iface, method, args, *_):
            if method == "GetConnectionUnixProcessID":
                assert args.unpack() == (":1.37",)
                return GLib.Variant("(u)", (42,))
            if method == "GetSessionByPID":
                assert args.unpack() == (42,)
                if direct:
                    return GLib.Variant("(o)", ("/session",))
                raise Gio.DBusError.new_for_dbus_error(f"{LOGIND}.NoSessionForPID", "test")
            if method == "GetUser":
                assert args.unpack() == (1000,)
                return GLib.Variant("(o)", ("/user",))
            if path == "/user":
                values = {"Display": GLib.Variant("(so)", ("1", "/session"))}
            else:
                assert path == "/session" and args.unpack() == (f"{LOGIND}.Session",)
                values = {
                    "User": GLib.Variant("(uo)", (1000, "/user")),
                    "Seat": GLib.Variant("(so)", (seat, "/seat" if seat else "/")),
                    "Remote": GLib.Variant("b", remote),
                    "Active": GLib.Variant("b", active),
                }
            return GLib.Variant("(a{sv})", (values,))

    service = ChargeBus.__new__(ChargeBus)
    service.bus = Bus()
    result = service._denied_session(":1.37", 1000)
    assert (diagnostic in result) if diagnostic else result == ""


def test_charging_policy_requires_admin_for_local_and_seatless_requests():
    from pathlib import Path
    from xml.etree import ElementTree

    from karbaal_guardian.identity import APPLICATION_ID

    directory = Path(__file__).resolve().parents[1] / "packaging/fedora/systemd"
    policy = ElementTree.parse(directory / f"{APPLICATION_ID}.policy")
    action = policy.find(f"./action[@id='{APPLICATION_ID}.manage-charging']")
    assert action is not None
    assert action.findtext("defaults/allow_active") == "auth_admin"
    assert action.findtext("defaults/allow_any") == "auth_admin"
    assert action.findtext("defaults/allow_inactive") == "no"
