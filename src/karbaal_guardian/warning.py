# SPDX-License-Identifier: GPL-3.0-or-later
"""Native presentation for foreground, simulated, and service-owned warnings."""

from collections.abc import Callable
from dataclasses import replace
from gettext import gettext as _
from math import ceil
from time import monotonic

from gi.repository import Adw, GLib, Gtk

from .alerts import CONFIRMATION, SNOOZE_SECONDS, LowBatteryWarning, WarningPolicy
from .core import Report
from .protection import AcknowledgmentMode, PowerAction

ACKNOWLEDGMENTS = {
    AcknowledgmentMode.STANDARD: _("Standard"),
    AcknowledgmentMode.PERSISTENT: _("Persistent"),
    AcknowledgmentMode.STRICT: _("Strict"),
}
ACTION_LABELS = {
    PowerAction.NOTIFY: _("Notification only"),
    PowerAction.HIBERNATE: _("Hibernate"),
    PowerAction.SUSPEND: _("Suspend"),
    PowerAction.SHUTDOWN: _("Shut down"),
}
ACTION_BUTTONS = {
    PowerAction.HIBERNATE: _("Hibernate Now"),
    PowerAction.SUSPEND: _("Suspend Now"),
    PowerAction.SHUTDOWN: _("Shut Down Now"),
}


class WarningWindow(Adw.Window):
    def __init__(self, owner: "WarningController") -> None:
        super().__init__(
            title=_("Low battery"),
            default_width=min(460, max(320, owner.parent.get_width())),
            default_height=520,
            transient_for=owner.parent,
            destroy_with_parent=True,
        )
        self.owner = owner
        self.connect("close-request", lambda *_: True)
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        page = Adw.PreferencesPage()
        toolbar = Adw.ToolbarView(content=page)
        toolbar.add_top_bar(header)
        self.set_content(toolbar)

        summary = Adw.PreferencesGroup(description=_("Simulation") if owner.simulation else "")
        page.add(summary)
        context = Gtk.Box(spacing=16)
        context.set_margin_bottom(12)
        self.reading = Gtk.Label(css_classes=["title-1", "numeric"], valign=Gtk.Align.CENTER)
        context.append(self.reading)
        details = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, valign=Gtk.Align.CENTER)
        self.threshold = Gtk.Label(xalign=0, wrap=True)
        self.profile = Gtk.Label(xalign=0, wrap=True)
        details.append(self.threshold)
        details.append(self.profile)
        context.append(details)
        summary.add(context)
        action_group = Adw.PreferencesGroup()
        self.action = Adw.ActionRow(title=_("Protective action"), use_markup=False)
        action_group.add(self.action)
        page.add(action_group)

        buttons = Adw.PreferencesGroup()
        page.add(buttons)
        self.phrase = Adw.EntryRow(
            title=_("Type %(phrase)s to continue or snooze") % {"phrase": CONFIRMATION}
        )
        self.phrase.connect("changed", lambda *_: self._set_dismissal_sensitivity())
        self.phrase.connect("apply", lambda *_: self._continue())
        buttons.add(self.phrase)
        self.continue_button = Adw.ButtonRow(title=_("Continue Working"))
        self.continue_button.connect("activated", self._continue)
        buttons.add(self.continue_button)
        self.snooze = Adw.ButtonRow(title=_("Snooze for 5 Minutes"))
        self.snooze.connect("activated", self._snooze)
        buttons.add(self.snooze)
        self.execute = Adw.ButtonRow(css_classes=["destructive-action"])
        self.execute.connect("activated", lambda *_: owner.execute(automatic=False))
        buttons.add(self.execute)
        self.cancel = Adw.ButtonRow(title=_("Cancel Automatic Action"))
        self.cancel.connect("activated", lambda *_: owner.cancel_countdown())
        buttons.add(self.cancel)
        self.refresh()
        self.set_focus(self.phrase if self.phrase.get_visible() else self.continue_button)

    def _may_dismiss(self) -> bool:
        return not self.phrase.get_visible() or self.phrase.get_text().strip() == CONFIRMATION

    def _set_dismissal_sensitivity(self) -> None:
        allowed = self._may_dismiss()
        self.continue_button.set_sensitive(allowed)
        self.snooze.set_sensitive(allowed)

    def _continue(self, *_args) -> None:
        if self._may_dismiss():
            self.owner.acknowledge()

    def _snooze(self, *_args) -> None:
        if self._may_dismiss():
            self.owner.snooze()

    def refresh(self) -> None:
        state = self.owner.state
        policy = self.owner.policy
        charge = _("Unavailable") if state.percentage is None else f"{state.percentage:.0f}%"
        self.reading.set_label(charge)
        self.reading.update_property(
            [Gtk.AccessibleProperty.LABEL],
            [_("Battery charge: %(charge)s") % {"charge": charge}],
        )
        self.threshold.set_label(
            _("Warning threshold: %(threshold)s%%")
            % {
                "threshold": policy.threshold,
            }
        )
        self.profile.set_label(_("Profile: %(profile)s") % {"profile": policy.profile})
        action = ACTION_LABELS[policy.action]
        self.action.set_title(
            _("Pending automatic action") if state.deadline is not None else _("Protective action")
        )
        if state.deadline is not None:
            action = _("%(action)s in %(seconds)s seconds") % {
                "action": action,
                "seconds": max(0, ceil(state.deadline - monotonic())),
            }
        detail = self.owner.detail
        self.action.set_subtitle(f"{action} · {detail}" if detail else action)
        self.phrase.set_visible(policy.acknowledgment is AcknowledgmentMode.STRICT)
        self._set_dismissal_sensitivity()
        self.execute.set_visible(policy.action in ACTION_BUTTONS)
        self.execute.set_title(ACTION_BUTTONS.get(policy.action, ""))
        self.execute.set_sensitive(state.can_act)
        self.cancel.set_visible(state.deadline is not None)


class WarningController:
    NOTIFICATION_ID = "low-battery"

    def __init__(
        self,
        parent: Gtk.Window,
        notify: Callable[[str, str, str, bool], None],
        withdraw: Callable[[str], None],
        simulate_action: Callable[[PowerAction, bool], None] | None = None,
    ) -> None:
        self.parent = parent
        self.notify = notify
        self.withdraw = withdraw
        self.simulate_action = simulate_action
        self.simulation = simulate_action is not None
        self.policy = WarningPolicy("", 20)
        self.state = LowBatteryWarning()
        self.window: WarningWindow | None = None
        self.announced = False
        self.notification_visible = False
        self.timer = 0
        self.remote: Callable[[str, str, str], None] | None = None
        self.episode = ""
        self.detail = ""

    def update_background(self, status: dict, respond, *, present: bool = False) -> None:
        episode = status.get("episode", "")
        if self.remote is None:
            self.clear()
        if episode != self.episode:
            self._close_window()
        self.remote = respond
        self.episode = episode
        self.detail = status.get("message", "")
        if not status.get("visible"):
            self._close_window()
            self._stop_timer()
            return
        self.policy = WarningPolicy(
            status["profile"],
            status["threshold"],
            AcknowledgmentMode(status["acknowledgment"]),
            PowerAction(status["action"]),
        )
        self.state.percentage = status["percent"] if status["percent"] >= 0 else None
        self.state.deadline = status["deadline"] if status["deadline"] >= 0 else None
        self.state.can_act = status["can_act"]
        if self.window is None and (
            present or self.policy.acknowledgment is not AcknowledgmentMode.STANDARD
        ):
            self.window = WarningWindow(self)
            self.window.present()
        elif self.window is not None:
            self.window.refresh()
        if self.window is not None and self.state.deadline is not None and not self.timer:
            self.timer = GLib.timeout_add_seconds(1, self._tick)
        elif self.state.deadline is None:
            self._stop_timer()

    def leave_background(self) -> None:
        if self.remote is not None:
            self.remote = None
            self.episode = ""
            self.detail = ""
            self.clear()

    def _respond(self, action: str) -> bool:
        if self.remote is None:
            return False
        phrase = self.window.phrase.get_text() if self.window is not None else ""
        self.remote(self.episode, action, phrase)
        return True

    def update(self, report: Report | None, policy: WarningPolicy, *, enabled: bool = True) -> None:
        if not enabled:
            self.clear()
            return
        if not self.simulation:
            policy = replace(policy, action=PowerAction.NOTIFY, automatic=False)
        if policy != self.policy and self.window is not None:
            self.window.phrase.set_text("")
        self.policy = policy
        self.state.update(report, policy, monotonic())
        self._sync()

    def _sync(self) -> None:
        if not self.state.active:
            self.clear()
            return
        visible = self.state.visible(monotonic())
        dialog = self.policy.acknowledgment is not AcknowledgmentMode.STANDARD
        if visible and not self.announced and self.state.percentage is not None:
            self.notify(
                self.NOTIFICATION_ID,
                _("Low battery"),
                _("Battery charge is %(percentage)s%%.")
                % {
                    "percentage": f"{self.state.percentage:.0f}",
                },
                dialog,
            )
            self.announced = True
            self.notification_visible = True
        if visible and dialog:
            if self.window is None:
                self.window = WarningWindow(self)
                self.window.present()
            else:
                self.window.refresh()
        elif self.window is not None:
            self._close_window()
        if not visible:
            self._withdraw()
        if self.state.deadline is not None or (
            self.state.snoozed_until is not None and monotonic() < self.state.snoozed_until
        ):
            if not self.timer:
                self.timer = GLib.timeout_add_seconds(1, self._tick)
        else:
            self._stop_timer()

    def _tick(self) -> bool:
        self.timer = 0
        if self.remote is not None:
            if self.window is not None:
                self.window.refresh()
                self.timer = GLib.timeout_add_seconds(1, self._tick)
        else:
            self.execute(automatic=True)
            self._sync()
        return GLib.SOURCE_REMOVE

    def _stop_timer(self) -> None:
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def _close_window(self) -> None:
        if self.window is not None:
            window = self.window
            self.window = None
            window.destroy()

    def clear(self) -> None:
        self.state.clear()
        self._withdraw()
        self._close_window()
        self._stop_timer()
        self.announced = False

    def _withdraw(self) -> None:
        if self.notification_visible:
            self.withdraw(self.NOTIFICATION_ID)
            self.notification_visible = False

    def present(self) -> None:
        if self.window is not None:
            self.window.present()

    def acknowledge(self) -> None:
        if self._respond("acknowledge"):
            return
        self.state.acknowledge()
        self._withdraw()
        self._sync()

    def snooze(self) -> None:
        if self._respond("snooze"):
            return
        self.state.snooze(monotonic(), SNOOZE_SECONDS)
        self._withdraw()
        self._sync()

    def cancel_countdown(self) -> None:
        if self._respond("cancel"):
            return
        self.state.deadline = None
        self._sync()

    def execute(self, *, automatic: bool) -> None:
        if not automatic and self._respond("execute"):
            return
        if self.simulate_action and self.state.take_action(monotonic(), automatic=automatic):
            self.simulate_action(self.policy.action, automatic)
            self._withdraw()
            self._sync()
