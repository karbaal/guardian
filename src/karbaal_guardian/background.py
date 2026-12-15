# SPDX-License-Identifier: GPL-3.0-or-later
"""Unprivileged Fedora graphical-session monitoring service."""

import hashlib
import json
import logging
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from signal import SIGTERM
from time import monotonic
from typing import Any

from gi.repository import Gio, GLib, GLibUnix

from .alerts import _low_readings
from .background_policy import ActionAvailability, BackgroundProtection
from .core import Report, Source
from .fedora import Fedora
from .hardware import Sysfs
from .identity import APPLICATION_ID
from .live import LiveMonitor
from .power import LOGIN, LOGIN_MANAGER, LOGIN_PATH, Logind
from .preferences import preference_path, write_json
from .profile_store import live_defaults, load_profiles
from .protection import Profile
from .services import Monitor
from .session_bus import INTERFACE_XML, MONITOR_BUS, MONITOR_PATH, NOTIFICATIONS, variants

LOG = logging.getLogger(__name__)


class BackgroundNotifications:
    def __init__(self, bus, open_warning) -> None:
        self.bus = bus
        self.open_warning = open_warning
        self.notification_id = 0
        self.episode = ""
        self.last: str | None = None
        self.subscriptions = [
            bus.signal_subscribe(
                NOTIFICATIONS,
                NOTIFICATIONS,
                "ActionInvoked",
                "/org/freedesktop/Notifications",
                None,
                Gio.DBusSignalFlags.NONE,
                self.invoked,
            ),
            bus.signal_subscribe(
                NOTIFICATIONS,
                NOTIFICATIONS,
                "NotificationClosed",
                "/org/freedesktop/Notifications",
                None,
                Gio.DBusSignalFlags.NONE,
                self.dismissed,
            ),
        ]

    def _call(self, name, args, response):
        return self.bus.call_sync(
            NOTIFICATIONS,
            "/org/freedesktop/Notifications",
            NOTIFICATIONS,
            name,
            args,
            GLib.VariantType.new(response),
            Gio.DBusCallFlags.NONE,
            750,
            None,
        ).unpack()

    def update(self, view: dict) -> None:
        if not view["visible"]:
            self.withdraw()
            self.last = None
            self.episode = ""
            return
        if view["episode"] != self.episode:
            self.withdraw()
            self.episode = view["episode"]
            self.last = None
        seconds = max(0, ceil(view["deadline"] - monotonic()))
        countdown = view["deadline"] >= 0
        body = (
            f"Battery charge is {view['percent']:.0f}%."
            if view["percent"] >= 0
            else "Battery reading unavailable."
        )
        if countdown:
            body += f" {view['action'].capitalize()} in {seconds} seconds."
        elif view["message"]:
            body += f" {view['message']}."
        if body == self.last or (self.last is not None and not self.notification_id):
            return
        try:
            self.notification_id = self._call(
                "Notify",
                GLib.Variant(
                    "(susssasa{sv}i)",
                    (
                        "Guardian",
                        self.notification_id,
                        "battery-low-symbolic",
                        "Low battery",
                        body,
                        ["default", "Open Guardian"],
                        variants({"desktop-entry": APPLICATION_ID, "resident": True}),
                        0,
                    ),
                ),
                "(u)",
            )[0]
        except GLib.Error:
            LOG.debug("desktop_notifications_unavailable")
        else:
            self.last = body

    def invoked(self, _bus, _name, _path, _interface, _member, parameters) -> None:
        identifier, action = parameters.unpack()
        if identifier == self.notification_id and action == "default":
            self.open_warning()

    def dismissed(self, _bus, _name, _path, _interface, _member, parameters) -> None:
        if parameters.unpack()[0] == self.notification_id:
            self.notification_id = 0

    def withdraw(self) -> None:
        if self.notification_id:
            try:
                self._call("CloseNotification", GLib.Variant("(u)", (self.notification_id,)), "()")
            except GLib.Error:
                LOG.debug("desktop_notification_withdrawal_failed")
            self.notification_id = 0

    def close(self) -> None:
        self.withdraw()
        for subscription in self.subscriptions:
            self.bus.signal_unsubscribe(subscription)


class BackgroundService:
    def __init__(self, bus, *, preferences: Path | None = None) -> None:
        self.bus = bus
        self.preferences = preferences or preference_path()
        self.path = self.preferences.with_name("profiles.json")
        self.boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        self.marker = self.preferences.with_name("background-dispatch.json")
        self.checkpoint = self.preferences.with_name("background-episode.json")
        self.saved_episode = self._read_checkpoint()
        self.pending_recovery = True
        self.engine = BackgroundProtection()
        self.monitor = Monitor(Fedora())
        self.live = LiveMonitor(
            self.monitor, self.publish, warning_interval=5, source_restarted=self.source_restarted
        )
        self.logind = Logind()
        self.notifications = BackgroundNotifications(bus, open_warning)
        self.sleeping = False
        self.resume_at = datetime.min.replace(tzinfo=UTC)
        self.report: Report | None = None
        self.dispatch_threshold: int | None = None
        self.marker_present = self._read_marker()
        self.last_sent: dict = {}
        self.logind_bus: Any = None
        self.sleep_subscription = 0
        self.udev_watch = 0
        self.udev_monitor = None
        self.profile_watch: Any = None
        self.timer = 0
        self.active_session = False

        self.info = Gio.DBusNodeInfo.new_for_xml(INTERFACE_XML)
        self.registration = bus.register_object(
            MONITOR_PATH, self.info.interfaces[0], self.handle, None, None
        )

    def start(self) -> None:
        self.live.start()
        self._watch_sleep()
        self._watch_power_supply()
        try:
            self.preferences.parent.mkdir(parents=True, exist_ok=True)
            self.profile_watch = Gio.File.new_for_path(
                str(self.preferences.parent)
            ).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
            self.profile_watch.connect("changed", self.settings_changed)
        except (OSError, GLib.Error):
            LOG.warning("profile_change_watch_unavailable", exc_info=True)
        self.timer = GLib.timeout_add_seconds(1, self.tick)

    def _watch_sleep(self) -> None:
        try:
            self.logind_bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            LOG.warning("logind_sleep_signals_unavailable")
            return
        self.sleep_subscription = self.logind_bus.signal_subscribe(
            LOGIN,
            LOGIN_MANAGER,
            "PrepareForSleep",
            LOGIN_PATH,
            None,
            Gio.DBusSignalFlags.NONE,
            self.prepare_for_sleep,
        )

    def _watch_power_supply(self) -> None:
        try:
            import pyudev

            monitor = pyudev.Monitor.from_netlink(pyudev.Context())
            monitor.filter_by(subsystem="power_supply")
            monitor.start()
            self.udev_monitor = monitor
            self.udev_watch = GLib.io_add_watch(
                monitor.fileno(), GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN, self.udev_changed
            )
        except (ImportError, OSError):
            LOG.warning("kernel_power_supply_events_unavailable")

    def udev_changed(self, _fd, _condition) -> bool:
        if self.udev_monitor is not None:
            while self.udev_monitor.poll(timeout=0) is not None:
                pass
            if not self.sleeping:
                self.live.refresh()
        return GLib.SOURCE_CONTINUE

    def settings_changed(self, _monitor, file, other, _event) -> None:
        paths = {item.get_path() for item in (file, other) if item is not None}
        if str(self.path) in paths or str(self.preferences) in paths:
            self.publish(self.report)
            self.live.refresh()

    def source_restarted(self) -> None:
        self.report = None
        self.engine.interrupt()
        self.emit()

    def prepare_for_sleep(self, _bus, _sender, _path, _interface, _method, parameters) -> None:
        self.sleeping = parameters.unpack()[0]
        self.live.invalidate()
        self.live.warning_pending = False
        self.report = None
        self.engine.interrupt()
        if not self.sleeping:
            self.resume_at = datetime.now(UTC)
        self.live.set_paused(self.sleeping)
        self.emit()

    def _read_checkpoint(self) -> dict:
        try:
            stored = json.loads(self.checkpoint.read_text(encoding="utf-8"))
            if isinstance(stored, dict) and stored.get("boot") == self.boot:
                return stored
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            LOG.warning("warning_checkpoint_unreadable", exc_info=True)
        return {}

    @staticmethod
    def _profile_key(profile: Profile) -> str:
        policy = json.dumps(asdict(profile), sort_keys=True).encode()
        return hashlib.sha256(policy).hexdigest()

    def _recover_episode(self, report: Report | None, profile: Profile | None) -> None:
        if not self.pending_recovery or profile is None or report is None:
            return
        if not BackgroundProtection.fresh(report) or not report.batteries:
            return
        _, uncertain, _ = _low_readings(report, profile.warning)
        if report.external_power is not True and (uncertain or report.external_power is None):
            return
        self.pending_recovery = False
        stored = self.saved_episode
        episode = stored.get("episode")
        if (
            self.engine.episode
            and not report.external_conflicting
            and isinstance(episode, str)
            and episode
            and stored.get("profile") == self._profile_key(profile)
        ):
            state = self.engine.warning
            self.engine.episode = episode
            state.acknowledged = stored.get("acknowledged") is True
            state.auto_canceled = stored.get("canceled") is True
            snooze = stored.get("snooze")
            if isinstance(snooze, (int, float)) and monotonic() < snooze <= monotonic() + 300:
                state.snoozed_until = snooze
            if state.acknowledged or state.auto_canceled or state.snoozed_until is not None:
                state.deadline = None

    def _checkpoint_episode(self) -> None:
        if self.pending_recovery or self.engine.profile is None:
            return
        state = self.engine.warning
        data = {
            "boot": self.boot,
            "profile": self._profile_key(self.engine.profile),
            "episode": self.engine.episode,
            "acknowledged": state.acknowledged,
            "canceled": state.auto_canceled,
            "snooze": state.snoozed_until,
        }
        if data != self.saved_episode:
            try:
                write_json(self.checkpoint, data)
                self.saved_episode = data
            except OSError:
                LOG.warning("warning_checkpoint_write_failed", exc_info=True)

    def _read_marker(self) -> bool:
        try:
            stored = json.loads(self.marker.read_text(encoding="utf-8"))
            if stored["boot"] != self.boot:
                return False
            threshold = stored.get("threshold")
            if type(threshold) is int and 1 <= threshold <= 100:
                self.dispatch_threshold = threshold
            return True
        except FileNotFoundError:
            return False
        except (OSError, ValueError, KeyError, TypeError):
            LOG.warning("power_action_marker_unreadable", exc_info=True)
            return True

    def _claim(self) -> bool:
        if self.marker_present or self.engine.profile is None:
            return False
        self.dispatch_threshold = self.engine.profile.warning
        try:
            write_json(
                self.marker, {"boot": self.boot, "threshold": self.dispatch_threshold}, durable=True
            )
        except OSError:
            LOG.exception("power_action_claim_write_failed")
            return False
        self.marker_present = True
        return True

    def _reset_marker(self, report: Report | None, profile: Profile | None) -> None:
        if (
            not self.marker_present
            or report is None
            or not BackgroundProtection.fresh(report)
            or report.external_conflicting
            or not report.batteries
            or profile is None
        ):
            return
        _, uncertain, below = _low_readings(report, profile.warning)
        if report.external_power is not True and (uncertain or below):
            return
        kernel = Sysfs().read()
        if kernel.issue or {battery.name for battery in kernel.batteries} != set(report.batteries):
            return
        if report.external_power is True:
            if kernel.external_power is not True:
                return
        else:
            if kernel.external_power is not False or self.dispatch_threshold is None:
                return
            kernel_report = replace(
                report, batteries={b.name: {Source.SYSFS: b} for b in kernel.batteries}
            )
            _, uncertain, below = _low_readings(
                kernel_report, max(profile.warning, self.dispatch_threshold)
            )
            if uncertain or below:
                return
        try:
            self.marker.unlink(missing_ok=True)
        except OSError:
            LOG.exception("power_action_claim_cleanup_failed")
        else:
            self.marker_present = False
            self.dispatch_threshold = None

    def _profile(self) -> Profile | None:
        try:
            return load_profiles(self.path, defaults=live_defaults(self.preferences)).active
        except (OSError, ValueError):
            LOG.warning("background_profile_unreadable")
            return None

    def _availability(self, action) -> ActionAvailability:
        if not self.active_session:
            return ActionAvailability(False, "Graphical login session is inactive")
        return ActionAvailability(*self.logind.available(action))

    def _graphical_session(self) -> bool:
        systemd = "org.freedesktop.systemd1"
        try:
            (target,) = self.bus.call_sync(
                systemd,
                "/org/freedesktop/systemd1",
                f"{systemd}.Manager",
                "GetUnit",
                GLib.Variant("(s)", ("graphical-session.target",)),
                GLib.VariantType.new("(o)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            ).unpack()
            (state,) = self.bus.call_sync(
                systemd,
                target,
                "org.freedesktop.DBus.Properties",
                "Get",
                GLib.Variant("(ss)", (f"{systemd}.Unit", "ActiveState")),
                GLib.VariantType.new("(v)"),
                Gio.DBusCallFlags.NONE,
                1000,
                None,
            ).unpack()
            return state == "active"
        except GLib.Error:
            return False

    def publish(self, report: Report | None) -> None:
        if self.sleeping or (report is not None and report.observed_at < self.resume_at):
            return
        self.report = report
        profile = self._profile()
        self.active_session = self._graphical_session()
        now = monotonic()
        availability = self._availability(profile.action) if profile else ActionAvailability(False)
        self._reset_marker(report, profile)
        self.engine.update(report, profile, availability, now)
        self._recover_episode(report, profile)
        if self.marker_present and self.engine.episode:
            self.engine.suppress_dispatch()
        self.live.warning_pending = self.engine.warning.visible(now)
        self.emit()

    def _dispatch_snapshot(self) -> Report | None:
        if self.sleeping or not self._graphical_session():
            return None
        # A fresh kernel read is mandatory at dispatch. If UPower disagrees,
        # the kernel view must not turn a plugged-in or uncertain system into
        # an eligible one. Match all discovered battery identities as well.
        combined = self.monitor.snapshot()
        kernel = Sysfs().read()
        if (
            not BackgroundProtection.fresh(combined)
            or kernel.issue
            or kernel.external_power is not False
            or combined.external_power is not False
            or combined.external_conflicting
            or {battery.name for battery in kernel.batteries} != set(combined.batteries)
            or not self.engine.safe_telemetry(combined)
        ):
            return None
        return replace(
            combined,
            batteries={battery.name: {Source.SYSFS: battery} for battery in kernel.batteries},
            external_power_source=Source.SYSFS,
        )

    def execute(self, episode: str, *, automatic: bool) -> None:
        try:
            self.engine.execute(
                episode,
                monotonic(),
                automatic=automatic,
                current_profile=self._profile,
                snapshot=self._dispatch_snapshot,
                available=self._availability,
                claim=self._claim,
                dispatch=self.logind.dispatch,
            )
        except (ValueError, GLib.Error, OSError) as exc:
            self.engine.notice = str(exc)
            self.engine.warning.deadline = None
            LOG.warning("protective_action_not_dispatched", extra={"reason": str(exc)})
            if not self.engine.dispatched:
                self.live.refresh()
        self.emit()

    def tick(self) -> bool:
        now = monotonic()
        state = self.engine.warning
        if self.engine.expire_stale():
            self.live.refresh()
        if state.deadline is not None and now >= state.deadline:
            self.execute(self.engine.episode, automatic=True)
        elif state.snoozed_until is not None and now >= state.snoozed_until:
            state.snoozed_until = None
            self.publish(self.report)
            self.live.refresh()
        else:
            self.emit()
        return GLib.SOURCE_CONTINUE

    def view(self) -> dict:
        state = self.engine.view(monotonic())
        state["monitor"] = (
            "sleeping"
            if self.sleeping
            else "active"
            if self.active_session
            and self.report is not None
            and datetime.now(UTC) - self.report.observed_at <= timedelta(seconds=75)
            else "waiting"
        )
        if not self.sleeping and self.engine.profile is None:
            state["monitor"] = "configuration-error"
        return state

    def emit(self) -> None:
        state = self.view()
        if state != self.last_sent:
            self.last_sent = state
            self.bus.emit_signal(
                None,
                MONITOR_PATH,
                MONITOR_BUS,
                "Changed",
                GLib.Variant("(a{sv})", (variants(state),)),
            )
        self.notifications.update(state)
        self._checkpoint_episode()

    def handle(self, _bus, _sender, _path, _interface, method, parameters, invocation) -> None:
        if method == "GetStatus":
            invocation.return_value(GLib.Variant("(a{sv})", (variants(self.view()),)))
            return
        episode, action, phrase = parameters.unpack()
        try:
            if action == "execute":
                if episode != self.engine.episode:
                    raise ValueError("This warning has expired")
                self.execute(episode, automatic=False)
            else:
                self.engine.respond(episode, action, phrase, monotonic())
                self.emit()
        except ValueError as exc:
            invocation.return_dbus_error(f"{MONITOR_BUS}.Error", str(exc))
        else:
            invocation.return_value(GLib.Variant("()", ()))

    def close(self) -> None:
        self.live.close()
        self.notifications.close()
        self.bus.unregister_object(self.registration)
        if self.timer:
            GLib.source_remove(self.timer)
        if self.profile_watch:
            self.profile_watch.cancel()
        if self.udev_watch:
            GLib.source_remove(self.udev_watch)
        if self.logind_bus is not None and self.sleep_subscription:
            self.logind_bus.signal_unsubscribe(self.sleep_subscription)


def open_warning() -> None:
    try:
        # Fixed desktop entry point. User configuration never supplies an executable.
        Gio.Subprocess.new(("/usr/bin/guardian-gtk", "--show-warning"), Gio.SubprocessFlags.NONE)
    except GLib.Error:
        LOG.warning("warning_window_launch_failed", exc_info=True)


def main() -> int:
    logging.basicConfig(level=logging.INFO)
    loop = GLib.MainLoop()
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    service = BackgroundService(bus)
    names = Gio.BusNameOwnerFlags.DO_NOT_QUEUE
    owner = Gio.bus_own_name_on_connection(
        bus, MONITOR_BUS, names, lambda *_: service.start(), lambda *_: loop.quit()
    )
    GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, SIGTERM, lambda: loop.quit() or GLib.SOURCE_REMOVE)
    try:
        loop.run()
    finally:
        service.close()
        Gio.bus_unown_name(owner)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
