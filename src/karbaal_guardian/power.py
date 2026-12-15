# SPDX-License-Identifier: GPL-3.0-or-later
"""Fedora power-action gate using the caller's existing logind permissions."""

from gi.repository import Gio, GLib

from .protection import PowerAction

LOGIN = "org.freedesktop.login1"
LOGIN_PATH = "/org/freedesktop/login1"
LOGIN_MANAGER = f"{LOGIN}.Manager"
# Treat block-weak inhibitors as mandatory even for the inhibitor's owner.
CHECK_ALL_INHIBITORS = 1
METHODS = {
    PowerAction.HIBERNATE: "Hibernate",
    PowerAction.SUSPEND: "Suspend",
    PowerAction.SHUTDOWN: "PowerOff",
}
REASONS = {
    "na": "Unavailable on this system",
    "no": "Permission denied",
    "challenge": "System authentication required",
    "inhibited": "Blocked by a system inhibitor",
    "inhibitor-blocked": "Blocked by a system inhibitor",
    "challenge-inhibitor-blocked": "Authentication required and blocked by a system inhibitor",
    "unknown": "System power capability unavailable",
}


class Logind:
    def __init__(self, bus=None) -> None:
        self.bus = bus

    def _call(self, method, parameters, signature):
        if self.bus is None or self.bus.is_closed():
            self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        return self.bus.call_sync(
            LOGIN,
            LOGIN_PATH,
            LOGIN_MANAGER,
            method,
            parameters,
            GLib.VariantType.new(signature),
            Gio.DBusCallFlags.NONE,
            2000,
            None,
        ).unpack()

    def available(self, action: PowerAction) -> tuple[bool, str]:
        if action is PowerAction.NOTIFY:
            return False, ""
        try:
            capability = self._call(f"Can{METHODS[action]}", None, "(s)")[0]
            category = "shutdown" if action is PowerAction.SHUTDOWN else "sleep"
            inhibitors = self._call("ListInhibitors", None, "(a(ssssuu))")[0]
            for what, _, _, mode, _, _ in inhibitors:
                if category in what.split(":") and mode in ("block", "block-weak"):
                    return False, REASONS["inhibited"]
        except GLib.Error:
            return False, REASONS["unknown"]
        return capability == "yes", REASONS.get(
            capability, "" if capability == "yes" else REASONS["unknown"]
        )

    def dispatch(self, action: PowerAction) -> None:
        self._call(
            f"{METHODS[action]}WithFlags", GLib.Variant("(t)", (CHECK_ALL_INHIBITORS,)), "()"
        )
