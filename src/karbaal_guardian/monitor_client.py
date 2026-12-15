# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop client for the opt-in systemd user monitor."""

from typing import Any

from gi.repository import Gio, GLib

from .session_bus import MONITOR_BUS, MONITOR_PATH, MONITOR_UNIT


class MonitorClient:
    def __init__(self, changed) -> None:
        self.changed = changed
        self.bus = None
        self.owner = ""
        self.enabled = False
        self.status: dict = {}
        self.subscription = 0
        self.closed = False
        self.systemctl: Any = None
        self.error = ""
        self.watch = Gio.bus_watch_name(
            Gio.BusType.SESSION,
            MONITOR_BUS,
            Gio.BusNameWatcherFlags.NONE,
            self.arrived,
            self.vanished,
        )
        self.run_systemctl("is-enabled")

    def arrived(self, bus, _name, owner) -> None:
        self.bus = bus
        self.owner = owner
        self.subscription = bus.signal_subscribe(
            owner,
            MONITOR_BUS,
            "Changed",
            MONITOR_PATH,
            None,
            Gio.DBusSignalFlags.NONE,
            self.receive,
        )
        self.changed()
        bus.call(
            owner,
            MONITOR_PATH,
            MONITOR_BUS,
            "GetStatus",
            None,
            GLib.VariantType.new("(a{sv})"),
            Gio.DBusCallFlags.NO_AUTO_START,
            3000,
            None,
            self.received_status,
            owner,
        )

    def received_status(self, bus, result, owner) -> None:
        try:
            status = bus.call_finish(result)
        except GLib.Error:
            return
        if not self.closed and self.owner == owner:
            self.status = status.unpack()[0]
            self.changed()

    def receive(self, _bus, sender, _path, _interface, _member, parameters) -> None:
        if not self.closed and sender == self.owner:
            self.status = parameters.unpack()[0]
            self.changed()

    def vanished(self, _bus, _name) -> None:
        self.disconnect()
        self.status = {}
        self.changed()

    def respond(self, episode: str, action: str, phrase: str) -> None:
        if self.bus is not None and self.owner:
            self.bus.call(
                self.owner,
                MONITOR_PATH,
                MONITOR_BUS,
                "Respond",
                GLib.Variant("(sss)", (episode, action, phrase)),
                GLib.VariantType.new("()"),
                Gio.DBusCallFlags.NO_AUTO_START,
                15000,
                None,
                self.response,
                None,
            )

    def response(self, bus, result, _data) -> None:
        try:
            bus.call_finish(result)
        except GLib.Error as exc:
            Gio.DBusError.strip_remote_error(exc)
            self.error = exc.message
            if not self.closed:
                self.changed()

    def set_enabled(self, enabled: bool) -> None:
        if self.systemctl is None:
            self.error = ""
            self.run_systemctl("enable" if enabled else "disable", "--now")

    def run_systemctl(self, operation: str, *options: str) -> None:
        try:
            self.systemctl = Gio.Subprocess.new(
                ("/usr/bin/systemctl", "--user", operation, *options, MONITOR_UNIT),
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE,
            )
        except GLib.Error as exc:
            self.error = exc.message
            return
        self.systemctl.communicate_utf8_async(None, None, self.systemctl_done, operation)

    def systemctl_done(self, process, result, operation) -> None:
        self.systemctl = None
        if self.closed:
            return
        try:
            _, output, error = process.communicate_utf8_finish(result)
            if operation == "is-enabled":
                self.enabled = output.strip() == "enabled"
            elif not process.get_successful():
                self.error = error.strip() or "Could not change background monitoring"
            else:
                self.enabled = operation == "enable"
        except GLib.Error as exc:
            self.error = exc.message
        if operation != "is-enabled":
            self.run_systemctl("is-enabled")
        self.changed()

    def disconnect(self) -> None:
        self.owner = ""
        if self.bus is not None and self.subscription:
            self.bus.signal_unsubscribe(self.subscription)
            self.subscription = 0

    def close(self) -> None:
        self.closed = True
        Gio.bus_unwatch_name(self.watch)
        self.disconnect()
