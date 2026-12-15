# SPDX-License-Identifier: GPL-3.0-or-later
"""Typed D-Bus boundary for privileged charge control."""

import logging
from enum import StrEnum
from pathlib import Path
from signal import SIGTERM
from time import monotonic

from gi.repository import Gio, GLib, GLibUnix

from .build_info import running_build
from .charge_service import ChargeError, ChargeMechanism, ChargeUnavailable
from .fedora import GioUPower
from .identity import APPLICATION_ID

LOG = logging.getLogger(__name__)
CHARGE_BUS = f"{APPLICATION_ID}.Charging"
CHARGE_PATH = "/" + CHARGE_BUS.replace(".", "/")
POLKIT = "org.freedesktop.PolicyKit1"
ACTION = f"{APPLICATION_ID}.manage-charging"
LOGIND = "org.freedesktop.login1"


class ChargeBusError(StrEnum):
    FAILED = "Error"
    BUSY = "Busy"
    REQUIRED = "AuthenticationRequired"
    DENIED = "AuthorizationDenied"
    CANCELLED = "AuthenticationCancelled"
    NO_AGENT = "AuthenticationAgentUnavailable"
    UNSUPPORTED_SESSION = "UnsupportedSession"
    AUTHORITY_UNAVAILABLE = "AuthorizationUnavailable"

    @property
    def dbus_name(self) -> str:
        return f"{CHARGE_BUS}.{self.value}"


XML = f"""
<node>
  <interface name="{CHARGE_BUS}">
    <method name="GetStatus"><arg type="a{{sv}}" direction="out"/></method>
    <method name="Apply"><arg type="u" direction="in"/></method>
    <method name="ApplyNonInteractive"><arg type="u" direction="in"/></method>
    <method name="StartOverride">
      <arg type="s" direction="in"/><arg type="u" direction="in"/>
      <arg type="s" direction="in"/><arg type="u" direction="in"/>
    </method>
    <method name="Restore"/>
  </interface>
</node>
"""
RESULT_TYPES = {
    "GetStatus": "(a{sv})",
    "Apply": "()",
    "ApplyNonInteractive": "()",
    "StartOverride": "()",
    "Restore": "()",
}


def variant_dict(payload):
    types = {str: "s", bool: "b", int: "i", float: "d"}
    return {key: GLib.Variant(types[type(value)], value) for key, value in payload.items()}


def active_charge_controller(bus, name: str) -> str:
    try:
        devices = GioUPower().devices()
    except OSError:
        raise ChargeUnavailable("Cannot verify whether UPower is managing charging") from None
    udevice = next((device for device in devices if device.get("NativePath") == name), None)
    if not udevice or type(udevice.get("ChargeThresholdEnabled")) is not bool:
        raise ChargeUnavailable("Cannot verify UPower threshold ownership")
    if udevice.get("ChargeThresholdEnabled") is True:
        return "UPower is actively managing charging thresholds"
    manager = "org.freedesktop.systemd1"
    for unit in ("tlp.service", "asusd.service"):
        try:
            path = bus.call_sync(
                manager,
                "/org/freedesktop/systemd1",
                f"{manager}.Manager",
                "GetUnit",
                GLib.Variant("(s)", (unit,)),
                GLib.VariantType.new("(o)"),
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            ).unpack()[0]
        except GLib.Error as exc:
            if Gio.DBusError.get_remote_error(exc) == f"{manager}.NoSuchUnit":
                continue
            raise ChargeUnavailable(
                "Could not check for competing power management services"
            ) from None
        try:
            state = bus.call_sync(
                manager,
                path,
                "org.freedesktop.DBus.Properties",
                "Get",
                GLib.Variant("(ss)", (f"{manager}.Unit", "ActiveState")),
                GLib.VariantType.new("(v)"),
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            ).unpack()[0]
        except GLib.Error:
            raise ChargeUnavailable(
                "Could not check for competing power management services"
            ) from None
        if state in ("active", "activating", "reloading"):
            return f"{unit} may manage charging thresholds"
    return ""


class ChargeBus:
    def __init__(self, bus, loop, state: Path) -> None:
        self.bus = bus
        self.loop = loop
        self.last_request = monotonic()
        self.pending = False
        self.build = running_build().summary()
        self.mechanism = ChargeMechanism(state, lambda name: active_charge_controller(bus, name))
        self.info = Gio.DBusNodeInfo.new_for_xml(XML)
        self.registration = bus.register_object(
            CHARGE_PATH, self.info.interfaces[0], self.handle, None, None
        )
        self.timer = GLib.timeout_add_seconds(5, self.reconcile)

    def reconcile(self) -> bool:
        self.mechanism.tick()
        lease = self.mechanism.lease
        if not self.pending and (lease is None or lease.recovery):
            if monotonic() - self.last_request >= 45:
                self.loop.quit()
                return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def stop(self) -> bool:
        lease = self.mechanism.lease
        if lease is not None and not lease.recovery:
            try:
                self.mechanism.restore(lease.uid, automatic=True)
            except (ChargeError, OSError, UnicodeError):
                LOG.warning("charge_override_remains_pending_after_service_stop", exc_info=True)
        self.loop.quit()
        return GLib.SOURCE_REMOVE

    def _sender_uid(self, sender: str) -> int:
        (uid,) = self.bus.call_sync(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus",
            "GetConnectionUnixUser",
            GLib.Variant("(s)", (sender,)),
            GLib.VariantType.new("(u)"),
            Gio.DBusCallFlags.NONE,
            1500,
            None,
        ).unpack()
        return int(uid)

    def _denied_session(self, sender: str, uid: int) -> str:
        """Explain a denial using logind. Polkit alone decides authorization."""

        def call(destination, path, interface, method, signature, args, reply):
            return self.bus.call_sync(
                destination,
                path,
                interface,
                method,
                GLib.Variant(signature, args),
                GLib.VariantType.new(reply),
                Gio.DBusCallFlags.NONE,
                1500,
                None,
            ).unpack()[0]

        def manager(method, value):
            return call(
                LOGIND,
                "/org/freedesktop/login1",
                f"{LOGIND}.Manager",
                method,
                "(u)",
                (value,),
                "(o)",
            )

        def properties(path, interface):
            return call(
                LOGIND,
                path,
                "org.freedesktop.DBus.Properties",
                "GetAll",
                "(s)",
                (f"{LOGIND}.{interface}",),
                "(a{sv})",
            )

        try:
            pid = call(
                "org.freedesktop.DBus",
                "/org/freedesktop/DBus",
                "org.freedesktop.DBus",
                "GetConnectionUnixProcessID",
                "(s)",
                (sender,),
                "(u)",
            )
            try:
                session = manager("GetSessionByPID", pid)
            except GLib.Error as exc:
                if Gio.DBusError.get_remote_error(exc) != f"{LOGIND}.NoSessionForPID":
                    raise
                # Desktop launchers can run in user-manager scopes outside the session cgroup.
                user = properties(manager("GetUser", uid), "User")
                _, session = user["Display"]
                if session == "/":
                    return "No graphical login session is associated with the caller"
            state = properties(session, "Session")
        except (GLib.Error, KeyError) as exc:
            if isinstance(exc, GLib.Error) and (
                Gio.DBusError.get_remote_error(exc) == f"{LOGIND}.NoSuchUser"
            ):
                return "No login session is associated with the caller"
            LOG.debug("Could not classify denied charging session: %s", exc)
            return ""
        if state.get("User", (None,))[0] != uid:
            return ""
        if state.get("Remote"):
            return "The current policy denied the remote login session"
        if not state.get("Seat", ("",))[0]:
            return "The current policy denied a session without a local seat"
        if state.get("Active") is False:
            return "The current policy denied the inactive login session"
        return ""

    @staticmethod
    def _fail(invocation, method: str, code: ChargeBusError, reason: str) -> None:
        LOG.warning("%s failed (%s): %s", method, code.value, reason)
        invocation.return_dbus_error(code.dbus_name, reason)

    def handle(self, _bus, sender, _path, _interface, method, parameters, invocation) -> None:
        self.last_request = monotonic()
        try:
            uid = self._sender_uid(sender)
            if method == "GetStatus":
                status = self.mechanism.status(uid)
                status["service_build"] = self.build
                invocation.return_value(GLib.Variant("(a{sv})", (variant_dict(status),)))
                return
            if self.pending:
                self._fail(invocation, method, ChargeBusError.BUSY, "Charging request pending")
                return
            if method not in ("Apply", "ApplyNonInteractive", "StartOverride", "Restore"):
                raise ChargeError("Unknown charging operation")
            interactive = method != "ApplyNonInteractive"
            self.bus.call(
                POLKIT,
                "/org/freedesktop/PolicyKit1/Authority",
                f"{POLKIT}.Authority",
                "CheckAuthorization",
                GLib.Variant(
                    "((sa{sv})sa{ss}us)",
                    (
                        ("system-bus-name", {"name": GLib.Variant("s", sender)}),
                        ACTION,
                        {},
                        int(interactive),
                        "",
                    ),
                ),
                GLib.VariantType.new("((bba{ss}))"),
                Gio.DBusCallFlags.NONE,
                90000,
                None,
                self.authorized,
                (sender, uid, method, parameters.unpack(), invocation),
            )
            self.pending = True
        except (ChargeError, GLib.Error) as exc:
            self._fail(invocation, method, ChargeBusError.FAILED, str(exc))

    def authorized(self, connection, result, data) -> None:
        sender, uid, method, args, invocation = data
        self.pending = False
        self.last_request = monotonic()
        try:
            ((authorized, challenge, details),) = connection.call_finish(result).unpack()
        except GLib.Error as exc:
            self._fail(invocation, method, ChargeBusError.AUTHORITY_UNAVAILABLE, str(exc))
            return
        if not authorized:
            reason = f"Polkit denied {ACTION} (challenge={challenge})"
            if details.get("polkit.dismissed") == "true":
                code = ChargeBusError.CANCELLED
            elif challenge:
                code = (
                    ChargeBusError.REQUIRED
                    if method == "ApplyNonInteractive"
                    else ChargeBusError.NO_AGENT
                )
            else:
                session = self._denied_session(sender, uid)
                code = ChargeBusError.UNSUPPORTED_SESSION if session else ChargeBusError.DENIED
                if session:
                    reason += f". {session}"
            self._fail(invocation, method, code, reason)
            return
        try:
            if self._sender_uid(sender) != uid:
                raise ChargeError("The charging request no longer has the original caller")
            if method in ("Apply", "ApplyNonInteractive"):
                self.mechanism.apply(uid, *args)
            elif method == "StartOverride":
                self.mechanism.start(uid, *args)
            else:
                self.mechanism.restore(uid)
            invocation.return_value(GLib.Variant("()", ()))
        except (ChargeError, GLib.Error, OSError, UnicodeError) as exc:
            self._fail(invocation, method, ChargeBusError.FAILED, str(exc))


def call_charge(method, arguments, callback) -> None:
    def connected(_source, result):
        try:
            bus = Gio.bus_get_finish(result)
        except GLib.Error as exc:
            callback(None, exc)
            return
        bus.call(
            CHARGE_BUS,
            CHARGE_PATH,
            CHARGE_BUS,
            method,
            arguments,
            GLib.VariantType.new(RESULT_TYPES[method]),
            Gio.DBusCallFlags.NONE,
            5000 if method == "GetStatus" else 95000,
            None,
            completed,
        )

    def completed(bus, result):
        try:
            response = bus.call_finish(result).unpack()
        except GLib.Error as exc:
            callback(None, exc)
        else:
            callback(response, None)

    Gio.bus_get(Gio.BusType.SYSTEM, None, connected)


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    loop = GLib.MainLoop()
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    service = ChargeBus(bus, loop, Path("/var/lib/karbaal-guardian-charging/override.json"))
    owner = Gio.bus_own_name_on_connection(
        bus, CHARGE_BUS, Gio.BusNameOwnerFlags.NONE, None, lambda *_: loop.quit()
    )
    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, SIGTERM, service.stop)
    try:
        loop.run()
    finally:
        Gio.bus_unown_name(owner)
        bus.unregister_object(service.registration)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
