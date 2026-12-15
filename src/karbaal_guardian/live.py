# SPDX-License-Identifier: GPL-3.0-or-later
"""GLib scheduling for the desktop's shared snapshot service."""

import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from gi.repository import Gio, GLib

from .core import Report, Source
from .fedora import BUS_NAME, DEVICE, PROPERTIES, ROOT
from .services import Monitor

LOG = logging.getLogger(__name__)


class LiveMonitor:
    def __init__(
        self,
        monitor: Monitor,
        update: Callable[[Report | None], None],
        *,
        warning_interval: int | None = None,
        source_restarted: Callable[[], None] | None = None,
    ) -> None:
        self.monitor = monitor
        self.source_restarted = source_restarted
        self.warning_interval = warning_interval
        self.update = update
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="guardian")
        self.running = False
        self.pending = False
        self.paused = False
        self.warning_pending = False
        self.closed = False
        self.generation = 0
        self.timer = 0
        self.bus: Any = None
        self.subscriptions: list[int] = []

    def start(self) -> None:
        Gio.bus_get(Gio.BusType.SYSTEM, None, self._watch)
        self.refresh()

    def _watch(self, connection, result) -> None:
        if self.closed:
            return
        try:
            self.bus = Gio.bus_get_finish(result)
        except GLib.Error:
            LOG.debug("system_bus_unavailable")
            return
        for sender, interface, signal, path, arg0 in (
            (BUS_NAME, PROPERTIES, "PropertiesChanged", None, DEVICE),
            (BUS_NAME, BUS_NAME, "DeviceAdded", ROOT, None),
            (BUS_NAME, BUS_NAME, "DeviceRemoved", ROOT, None),
            (
                "org.freedesktop.DBus",
                "org.freedesktop.DBus",
                "NameOwnerChanged",
                "/org/freedesktop/DBus",
                BUS_NAME,
            ),
        ):
            self.subscriptions.append(
                self.bus.signal_subscribe(
                    sender,
                    interface,
                    signal,
                    path,
                    arg0,
                    Gio.DBusSignalFlags.NONE,
                    self._owner_changed if signal == "NameOwnerChanged" else self._changed,
                )
            )

    def _changed(self, *args) -> None:
        if not self.paused or self.warning_pending:
            self.refresh()

    def _owner_changed(self, *args) -> None:
        self.invalidate()
        if self.source_restarted:
            self.source_restarted()
        self._changed(*args)

    def invalidate(self) -> None:
        """Discard the result of a collection that crossed a lifecycle boundary."""
        self.generation += 1

    def refresh(self) -> bool:
        if self.closed:
            return False
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.running:
            self.pending = True
        else:
            self.running = True
            generation = self.generation
            future = self.pool.submit(self.monitor.snapshot)
            future.add_done_callback(
                lambda completed: GLib.idle_add(self._complete, completed, generation)
            )
        return False

    def _complete(self, future: Future[Report], generation: int) -> bool:
        if self.closed:
            return False
        self.running = False
        try:
            report = future.result()
        except Exception:
            LOG.exception("battery_snapshot_failed")
            report = None
        if generation == self.generation:
            self.update(report)
        if self.pending:
            self.pending = False
            if not self.paused or self.warning_pending:
                self.refresh()
        elif not self.paused or self.warning_pending:
            interval = 15 if report is None or Source.UPOWER in report.issues else 60
            if self.warning_pending and self.warning_interval is not None:
                interval = min(interval, self.warning_interval)
            self.timer = GLib.timeout_add_seconds(interval, self._timeout)
        return False

    def _timeout(self) -> bool:
        self.timer = 0
        return self.refresh()

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        if self.timer and paused and not self.warning_pending:
            GLib.source_remove(self.timer)
            self.timer = 0
        if not paused:
            self.refresh()

    def close(self) -> None:
        self.closed = True
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        if self.bus is not None:
            for subscription in self.subscriptions:
                self.bus.signal_unsubscribe(subscription)
        self.pool.shutdown(wait=False, cancel_futures=True)
