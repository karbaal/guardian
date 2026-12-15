# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Dashboard controls backed exclusively by simulated readback."""

from gettext import gettext as _
from time import monotonic

from gi.repository import Adw, GLib, GObject, Gtk

from .core import Report, measurements, number
from .protection import ChargingMode, ChargingOverride, ChargingState, Profile, ReturnCondition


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


class ChargingControls(Adw.PreferencesGroup):
    __gsignals__ = {"mode-changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    CONDITIONS = {
        ReturnCondition.FULL: _("At 100%"),
        ReturnCondition.TIMER: _("After a timer"),
        ReturnCondition.UNPLUG: _("On unplug"),
    }

    def __init__(self, profile: Profile, *, simulation: bool) -> None:
        super().__init__(title=_("Charging controls"))
        self.profile = profile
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

        self.status = Adw.ActionRow(title=_("Effective charging mode"), use_markup=False)
        actions = Gtk.MenuButton(label=_("Controls"), valign=Gtk.Align.CENTER)
        menu = Gtk.Popover()
        options = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        options.set_margin_top(6)
        options.set_margin_bottom(6)
        options.set_margin_start(6)
        options.set_margin_end(6)
        self.pause = Gtk.Button(label=_("Pause Charging"), css_classes=["flat"])
        self.full = Gtk.Button(label=_("Charge to 100% Temporarily"), css_classes=["flat"])
        self.resume = Gtk.Button(label=_("Resume Profile Charging"), css_classes=["flat"])
        for button, callback in (
            (self.pause, self._pause),
            (self.full, self._full_dialog),
            (self.resume, self._resume),
        ):
            button.connect("clicked", lambda *_: menu.popdown())
            button.connect("clicked", callback)
            options.append(button)
        menu.set_child(options)
        actions.set_popover(menu)
        self.status.add_suffix(actions)
        self.add(self.status)
        self.message = Adw.ActionRow(use_markup=False)
        self.add(self.message)
        self._refresh()

    @property
    def observed(self) -> ChargingState | None:
        return self.charger.observed if self.charger else None

    def set_profile(self, profile: Profile) -> None:
        self.profile = profile
        if self.charger is not None:
            if ChargingState.effective(profile, self.override) != self.observed:
                self._apply(self.override)
            else:
                self._refresh()

    def update(self, report: Report | None) -> None:
        self.report = report
        self._expire()
        self._refresh()

    def _percentage(self) -> float | None:
        if self.report is None or len(self.report.batteries) != 1:
            return None
        battery = next(iter(self.report.batteries.values()))
        return number(measurements(battery).get("percentage", (None,))[0], 100)

    def _refresh(self) -> None:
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
        self.resume.set_label(
            _("Cancel Override and Resume Profile")
            if observed is not None and observed.mode is ChargingMode.FULL
            else _("Resume Profile Charging")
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
        return _("Simulated · %(profile)s (%(maximum)s%%)") % {
            "profile": self.profile.name,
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
            self._apply(ChargingOverride(ChargingMode.PAUSED))

    def _resume(self, _row) -> None:
        if self.resume.get_sensitive():
            self._apply(None)

    def _full_dialog(self, _row) -> None:
        if not self.full.get_sensitive():
            return
        dialog = Adw.AlertDialog(
            heading=_("Charge to 100% temporarily?"),
            body=_(
                "Unplugging requests a return to the profile. Closing the simulator "
                "clears the override."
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
        dialog.add_response("start", _("Start Preview"))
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
        self.close()
        if self.override and self.override.deadline is not None and not self.auto_return_failed:
            delay = max(1, round(self.override.deadline - monotonic()))
            self.timer = GLib.timeout_add_seconds(delay, self._tick)

    def close(self) -> None:
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
