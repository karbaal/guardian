# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Dashboard controls backed by the selected charging interface."""

import logging
from collections.abc import Callable
from enum import Enum, auto
from gettext import gettext as _
from time import monotonic

from gi.repository import Adw, Gio, GLib, GObject, Gtk

from .charge_bus import ChargeBusError
from .core import Capability, Report, measurements, number
from .protection import ChargingMode, ChargingOverride, ChargingState, Profile, ReturnCondition

LOG = logging.getLogger(__name__)

CHARGING_ERRORS = {
    ChargeBusError.BUSY.dbus_name: _("Another charging request is in progress. Try again shortly."),
    ChargeBusError.REQUIRED.dbus_name: _(
        "Administrator authentication is required. Select Authorize and Apply "
        "to open the system prompt."
    ),
    ChargeBusError.DENIED.dbus_name: _(
        "Charging authorization was denied by system policy or administrator authentication."
    ),
    ChargeBusError.CANCELLED.dbus_name: _(
        "Authentication was canceled. Apply the limit again to reopen the prompt."
    ),
    ChargeBusError.NO_AGENT.dbus_name: _(
        "The authentication agent is unavailable. Unlock your GNOME session and retry. "
        "If the prompt is still missing, sign out and back in."
    ),
    ChargeBusError.UNSUPPORTED_SESSION.dbus_name: _(
        "System policy blocks charging changes in this session. "
        "Use an active local GNOME session or a remote session authorized by system policy."
    ),
    ChargeBusError.AUTHORITY_UNAVAILABLE.dbus_name: _(
        "System authentication did not respond. Try again or check Hardware Diagnostics."
    ),
    ChargeBusError.FAILED.dbus_name: _(
        "The charging operation failed. Check Hardware Diagnostics for details."
    ),
    "org.freedesktop.DBus.Error.UnknownMethod": _(
        "The charging service uses a different application version. "
        "Close and reopen Guardian after the package update."
    ),
}


class SimulatedCharger:
    def __init__(self, observed: ChargingState) -> None:
        self.observed = observed
        self.fail_next = False

    def apply_and_read(self, requested: ChargingState) -> ChargingState:
        if self.fail_next:
            self.fail_next = False
        else:
            self.observed = requested
        return self.observed


class ChargingRequest(Enum):
    CHECKING_LIMIT = auto()
    CHECKING_AUTHORIZATION = auto()
    AUTHORIZING = auto()
    VERIFYING = auto()


class ChargingControls(Adw.PreferencesGroup):
    __gsignals__ = {"mode-changed": (GObject.SignalFlags.RUN_FIRST, None, ())}
    diagnostic_details = GObject.Property(type=str, default="")

    CONDITIONS = {
        ReturnCondition.FULL: _("At 100%"),
        ReturnCondition.TIMER: _("After a timer"),
        ReturnCondition.UNPLUG: _("On unplug"),
    }

    def __init__(
        self, profile: Profile, *, simulation: bool, live_call: Callable | None = None
    ) -> None:
        super().__init__(title=_("Charging controls"))
        self.profile = profile
        self.live_call = live_call
        self.live_status: dict = {}
        self.live_error = ""
        self.last_operation_error = ""
        self.status_error = ""
        self.request: ChargingRequest | None = None
        self.authorization_required = False
        self.interactive_limit = False
        self.expected_readback: dict[str, int | str | bool] = {}
        self.live_reading = False
        self.live_read_again = False
        self.closed = False
        self.charger = (
            SimulatedCharger(ChargingState.effective(profile, None)) if simulation else None
        )
        self.override: ChargingOverride | None = None
        self.report: Report | None = None
        self.allow_pause = True
        self.allow_full = True
        self.readback_failed = False
        self.auto_return_failed = False
        self.timer = 0

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.quick_actions = Gtk.Box(homogeneous=True, spacing=8)
        self.pause = Gtk.Button(label=_("Pause Charging"))
        self.resume = Gtk.Button(label=_("Resume Charging"))
        self.pause.connect("clicked", self._pause)
        self.resume.connect("clicked", self._resume)
        self.quick_actions.append(self.pause)
        self.quick_actions.append(self.resume)
        content.append(self.quick_actions)

        status_group = Adw.PreferencesGroup()
        self.status = Adw.ActionRow(title=_("Effective charging mode"), use_markup=False)
        self.full = Gtk.Button(label=_("Charge to 100%"), valign=Gtk.Align.CENTER)
        self.full.set_tooltip_text(_("Temporarily charge to 100%"))
        self.full.connect("clicked", self._full_dialog)
        self.status.add_suffix(self.full)
        self.apply = Gtk.Button(label=_("Apply Charge Limit"), valign=Gtk.Align.CENTER)
        self.apply.set_visible(not simulation)
        self.apply.connect("clicked", self._apply_live)
        self.status.add_suffix(self.apply)
        status_group.add(self.status)
        self.message = Adw.ActionRow(use_markup=False)
        status_group.add(self.message)
        content.append(status_group)
        self.add(content)
        self._refresh()

    @property
    def observed(self) -> ChargingState | None:
        return self.charger.observed if self.charger else None

    @property
    def live_busy(self) -> bool:
        return self.request is not None

    def set_profile(self, profile: Profile) -> None:
        changed = (profile.id, profile.maximum) != (self.profile.id, self.profile.maximum)
        if changed:
            self.live_error = ""
            self.authorization_required = False
        self.profile = profile
        if changed and self.live_call is not None:
            self._apply_profile_limit()
            return
        if self.charger is not None:
            if ChargingState.effective(profile, self.override) != self.observed:
                self._apply(self.override)
        self._refresh()

    def update(self, report: Report | None) -> None:
        self.report = report
        if self.live_call is not None:
            self.refresh_live()
        self._expire()
        self._refresh()

    def _percentage(self) -> float | None:
        if self.report is None or len(self.report.batteries) != 1:
            return None
        battery = next(iter(self.report.batteries.values()))
        return number(measurements(battery).get("percentage", (None,))[0], 100)

    def _refresh(self) -> None:
        if self.live_call is not None:
            self._refresh_live_ui()
            return
        self.apply.set_sensitive(False)
        observed = self.observed
        eligible = (
            observed is not None
            and self.report is not None
            and self.report.external_power is True
            and self._percentage() is not None
        )
        self.pause.set_sensitive(
            eligible
            and self.allow_pause
            and observed is not None
            and observed.mode is not ChargingMode.PAUSED
        )
        self.full.set_sensitive(
            eligible
            and self.allow_full
            and observed is not None
            and observed.mode is not ChargingMode.FULL
        )
        self.resume.set_sensitive(
            observed is not None
            and (observed.mode is not ChargingMode.PROFILE or self.readback_failed)
        )
        self.resume.set_tooltip_text(
            _("Cancel the override and resume profile charging")
            if observed is not None and observed.mode is ChargingMode.FULL
            else _("Resume profile charging")
        )
        if observed is None:
            mode = _("Managed outside Guardian")
            message = _(
                "Live charging controls are unavailable. A charge limit alone "
                "does not establish pause or resume support."
            )
        elif self.readback_failed:
            mode = self._mode_label(observed)
            message = _(
                "Simulated readback did not match. The previous mode is shown. "
                "Retry the request or resume profile charging."
            )
        else:
            mode = self._mode_label(observed)
            if eligible:
                unavailable = [
                    label
                    for supported, label in (
                        (self.allow_pause, _("pause charging")),
                        (self.allow_full, _("temporary full charging")),
                    )
                    if not supported
                ]
                message = (
                    _("Unavailable on this simulated battery: %s.") % ", ".join(unavailable)
                    if unavailable
                    else ""
                )
            else:
                message = _("Connect simulated AC power and provide a battery reading.")
        self.status.set_subtitle(mode)
        self.message.set_title(message)
        self.message.set_visible(bool(message))

    def _mode_label(self, observed: ChargingState) -> str:
        if observed.mode is ChargingMode.PAUSED:
            return _("Simulated · Charging paused")
        if observed.mode is ChargingMode.FULL:
            condition = self.CONDITIONS[self.override.until] if self.override else ""
            return _("Simulated · 100%% temporarily · %(condition)s") % {"condition": condition}
        if observed.maximum != self.profile.maximum:
            return _("Simulated · Previous profile target (%s%%)") % observed.maximum
        return _("Simulated · Profile target (%(maximum)s%%)") % {
            "maximum": observed.maximum,
        }

    def _apply(self, override: ChargingOverride | None) -> bool:
        if self.charger is None:
            return False
        requested = ChargingState.effective(self.profile, override)
        before = self.charger.observed
        readback = self.charger.apply_and_read(requested)
        self.readback_failed = readback != requested
        if not self.readback_failed:
            self.override = override
            self.auto_return_failed = False
        self._sync_timer()
        self._refresh()
        if readback != before:
            self.emit("mode-changed")
        return not self.readback_failed

    def _pause(self, _row) -> None:
        if self.pause.get_sensitive():
            if self.live_call is not None:
                self._live_operation(
                    "StartOverride",
                    GLib.Variant("(susu)", ("paused", self.profile.maximum, "unplug", 10800)),
                    {"override": "paused", "can_restore": True},
                )
            else:
                self._apply(ChargingOverride(ChargingMode.PAUSED))

    def _resume(self, _row) -> None:
        if self.resume.get_sensitive():
            if self.live_call is not None:
                self._live_operation("Restore", None, {"override": ""})
            else:
                self._apply(None)

    def _full_dialog(self, _row) -> None:
        if not self.full.get_sensitive():
            return
        dialog = Adw.AlertDialog(
            heading=_("Charge to 100% temporarily?"),
            body=_(
                "Unplugging requests a return to the profile. Closing the simulator "
                "clears the override."
            )
            if self.charger is not None
            else _(
                "Guardian restores the verified profile limit when unplugged, at the selected "
                "condition, or within three hours. Starting requires authorization."
            ),
        )
        group = Adw.PreferencesGroup()
        condition = Adw.ComboRow(
            title=_("Return to profile"),
            model=Gtk.StringList.new(list(self.CONDITIONS.values())),
        )
        duration = Adw.SpinRow.new_with_range(1, 180, 1)
        duration.set_title(_("Time limit (minutes)"))
        duration.set_value(30)
        duration.set_visible(False)
        condition.connect(
            "notify::selected", lambda row, _: duration.set_visible(row.get_selected() == 1)
        )
        group.add(condition)
        group.add(duration)
        dialog.set_extra_child(group)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("start", _("Start Preview") if self.charger else _("Start Override"))
        dialog.set_close_response("cancel")
        dialog.set_response_appearance("start", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect(
            "response::start",
            lambda *_: self.start_full(
                list(self.CONDITIONS)[condition.get_selected()], round(duration.get_value())
            ),
        )
        dialog.present(self)

    def start_full(self, condition: ReturnCondition, minutes: int) -> None:
        if self.full.get_sensitive():
            if condition is ReturnCondition.FULL and self._percentage() == 100:
                return
            if self.live_call is not None:
                seconds = 60 * minutes if condition is ReturnCondition.TIMER else 10800
                self._live_operation(
                    "StartOverride",
                    GLib.Variant(
                        "(susu)", ("full", self.profile.maximum, condition.value, seconds)
                    ),
                    {"override": "full", "can_restore": True},
                )
                return
            deadline = monotonic() + 60 * minutes if condition is ReturnCondition.TIMER else None
            self._apply(ChargingOverride(ChargingMode.FULL, condition, deadline))

    def _expire(self) -> None:
        ac = self.report.external_power if self.report is not None else None
        if (
            self.override is not None
            and not self.auto_return_failed
            and self.override.expired(ac=ac, percentage=self._percentage(), now=monotonic())
        ):
            if not self._apply(None):
                self.auto_return_failed = True
                self._sync_timer()

    def _tick(self) -> bool:
        self.timer = 0
        self._expire()
        self._sync_timer()
        return GLib.SOURCE_REMOVE

    def _sync_timer(self) -> None:
        self._stop_timer()
        if self.override and self.override.deadline is not None and not self.auto_return_failed:
            delay = max(1, round(self.override.deadline - monotonic()))
            self.timer = GLib.timeout_add_seconds(delay, self._tick)

    def close(self) -> None:
        self.closed = True
        self._stop_timer()

    def _stop_timer(self) -> None:
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def refresh_live(self) -> bool:
        self._stop_timer()
        if self.live_call is not None and not self.closed and not self.live_reading:
            self.live_reading = True
            self.live_call("GetStatus", None, self._live_readback)
        return GLib.SOURCE_REMOVE

    def _live_readback(self, response, error) -> None:
        self.live_reading = False
        if self.closed:
            return
        if self.live_read_again:
            self.live_read_again = False
            self.refresh_live()
            return
        if error is not None:
            self.live_status = {}
            self.status_error = str(error)
        else:
            self.live_status = response[0]
            self.status_error = self.live_status.get("message", "")
        if self.request is ChargingRequest.CHECKING_LIMIT:
            self._checked_limit()
        elif self.request is ChargingRequest.VERIFYING:
            self.request = None
            if not self.live_error and any(
                self.live_status.get(key) != value for key, value in self.expected_readback.items()
            ):
                self.last_operation_error = (
                    f"Expected charging readback {self.expected_readback}, got {self.live_status}"
                )
                LOG.warning("%s", self.last_operation_error)
                self.live_error = _(
                    "The driver did not confirm the requested charging change. "
                    "Check the reported setting and retry."
                )
        self._refresh()
        if self.live_status.get("override") or self.live_busy:
            self._stop_timer()
            self.timer = GLib.timeout_add_seconds(5, self.refresh_live)

    def _apply_live(self, _button) -> None:
        if self.apply.get_sensitive():
            self._apply_profile_limit(interactive=self.authorization_required)

    def _apply_profile_limit(self, *, interactive: bool = False) -> None:
        if self.live_call is None or self.live_busy:
            return
        self.expected_readback = {
            "end": self.profile.maximum,
            "limit": Capability.SUPPORTED.value,
            "override": "",
        }
        self.live_error = ""
        self.interactive_limit = interactive
        self.request = ChargingRequest.CHECKING_LIMIT
        self._refresh()
        self._read_after_request()

    def _checked_limit(self) -> None:
        data = self.live_status
        override = data.get("override")
        limit = self.expected_readback["end"]
        if override and (override != "recovery" or not data.get("can_restore")):
            self.live_error = _("Restore the charging override before applying another limit.")
        elif data.get("limit") == Capability.CONFLICTING:
            self.live_error = _("Another service manages charging. Check Hardware Diagnostics.")
        elif data.get("limit") != Capability.SUPPORTED:
            self.live_error = _(
                "Guardian cannot verify charge limit control. Check Hardware Diagnostics."
            )
        elif override or data.get("end") != limit:
            method = "Apply" if self.interactive_limit else "ApplyNonInteractive"
            self._send_live_operation(method, GLib.Variant("(u)", (limit,)))
            return
        else:
            self.authorization_required = False
        self.request = None

    def _live_operation(
        self, method: str, argument, expected_readback: dict[str, int | str | bool]
    ) -> None:
        if self.live_call is None or self.live_busy:
            return
        self.expected_readback = expected_readback
        self.live_error = ""
        self._send_live_operation(method, argument)

    def _send_live_operation(self, method: str, argument) -> None:
        assert self.live_call is not None
        self.request = (
            ChargingRequest.CHECKING_AUTHORIZATION
            if method == "ApplyNonInteractive"
            else ChargingRequest.AUTHORIZING
        )
        self._refresh()
        self.live_call(
            method, argument, lambda _response, error: self._live_complete(method, error)
        )

    def _live_complete(self, method: str, error: GLib.Error | None) -> None:
        if self.closed:
            return
        self.request = ChargingRequest.VERIFYING
        name = Gio.DBusError.get_remote_error(error) if error is not None else None
        if method in ("Apply", "ApplyNonInteractive"):
            self.authorization_required = name in {
                ChargeBusError.REQUIRED.dbus_name,
                ChargeBusError.CANCELLED.dbus_name,
                ChargeBusError.NO_AGENT.dbus_name,
            } or (method == "Apply" and name == ChargeBusError.DENIED.dbus_name)
        if error is not None:
            self.last_operation_error = f"{method}: {error}"
            LOG.warning("Charging operation failed: %s", self.last_operation_error)
            self.live_error = CHARGING_ERRORS.get(
                name or "",
                _("Could not verify the charging change. Check Hardware Diagnostics and retry."),
            )
        self._refresh()
        self._read_after_request()

    def _read_after_request(self) -> None:
        if self.live_reading:
            self.live_read_again = True
        else:
            self.refresh_live()

    def _refresh_live_ui(self) -> None:
        data = self.live_status
        supported = data.get("limit") == Capability.SUPPORTED
        pause = data.get("pause") == Capability.SUPPORTED
        end = data.get("end", -1)
        override = data.get("override", "")
        owned = data.get("can_restore", False)
        eligible = not self.live_busy and data.get("ac", False) and not override
        self.apply.set_sensitive(
            supported
            and not self.live_busy
            and (not override or (override == "recovery" and owned))
        )
        self.apply.set_label(
            _("Authorize and Apply")
            if self.authorization_required
            else _("Reapply Charge Limit")
            if override == "recovery"
            else _("Apply Charge Limit")
        )
        self.pause.set_sensitive(eligible and pause and data.get("mode") == "auto")
        self.resume.set_sensitive(not self.live_busy and owned)
        self.resume.set_label(_("Cancel Override") if override == "full" else _("Resume Charging"))
        self.full.set_sensitive(
            eligible
            and supported
            and end == self.profile.maximum
            and end < 100
            and data.get("mode") in ("", "auto")
        )
        target = self.profile.maximum
        if end >= 0:
            readback = _("Selected %(requested)s%% · Driver reports %(observed)s%%") % {
                "requested": target,
                "observed": end,
            }
        else:
            readback = _("Selected %s%% · Driver readback unavailable") % target
        if self.live_busy:
            label = _("Charging change pending")
        elif self.authorization_required:
            label = _("Selected limit awaiting authorization")
        elif self.live_error and "end" in self.expected_readback:
            label = _("Selected limit failed")
        elif override in ("full", "paused", "restoring", "recovery"):
            label = {
                "full": _("Temporary limit active"),
                "paused": _("Charging paused"),
                "restoring": _("Restoring previous charging settings"),
                "recovery": _("Charging override needs recovery"),
            }[override]
        elif end == target and supported:
            label = _("Selected limit applied")
        else:
            label = _("Selected limit not applied")
        status = f"{label} · {readback}"
        details = self.live_error
        if self.request is ChargingRequest.CHECKING_LIMIT:
            details = _("Checking the current driver limit…")
        elif self.request is ChargingRequest.CHECKING_AUTHORIZATION:
            details = _("Checking charging authorization…")
        elif self.request is ChargingRequest.AUTHORIZING:
            details = _("Waiting for charging authorization and readback…")
        elif self.request is ChargingRequest.VERIFYING:
            details = _("Verifying the charging change with the driver…")
        elif not data:
            details = details or _("The installed charging service is unavailable.")
        elif not details:
            if override == "recovery":
                details = _(
                    "Restore the previous charging settings before starting another override."
                )
            elif data.get("limit") == Capability.CONFLICTING:
                details = _("Another service manages charging. Check Hardware Diagnostics.")
            elif not supported:
                details = _(
                    "Guardian cannot verify charge limit control. Check Hardware Diagnostics."
                )
            elif end != target and not override:
                details = _("Apply the selected limit to change the driver's current setting.")
            elif not pause:
                details = _("Pause and Resume are unavailable on this battery.")
        self.status.set_subtitle(status)
        self.message.set_title(details)
        self.message.set_visible(bool(details))
        service_build = data.get("service_build")
        build_detail = _("Running charging service: %s") % service_build if service_build else ""
        diagnostic = "\n".join(
            filter(None, (build_detail, self.last_operation_error, self.status_error))
        )
        if self.diagnostic_details != diagnostic:
            self.diagnostic_details = diagnostic
