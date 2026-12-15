# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Libadwaita desktop application."""

import logging
from dataclasses import replace
from datetime import UTC, datetime
from enum import IntEnum
from gettext import gettext as _
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from .alerts import DEFAULT_LOW_BATTERY_THRESHOLD, WarningPolicy  # noqa: E402
from .build_info import operating_system, running_build, version_diagnostics  # noqa: E402
from .charge_bus import call_charge  # noqa: E402
from .charging_controls import ChargingControls  # noqa: E402
from .core import Battery, Report, Source  # noqa: E402
from .dashboard import DASHBOARD_CSS, BatterySummary  # noqa: E402
from .fedora import Fedora  # noqa: E402
from .identity import APPLICATION_ID  # noqa: E402
from .live import LiveMonitor  # noqa: E402
from .monitor_client import MonitorClient  # noqa: E402
from .preferences import (  # noqa: E402
    load_acknowledgment,
    load_threshold,
    preference_path,
    save_acknowledgment,
    save_threshold,
)
from .presentation import external, metric_rows, threshold_rows  # noqa: E402
from .profile_store import live_defaults  # noqa: E402
from .profiles import PROFILE_CSS, ProfilePicker  # noqa: E402
from .protection import ChargingMode, PowerAction, ProfileLibrary  # noqa: E402
from .services import Monitor  # noqa: E402
from .warning import ACKNOWLEDGMENTS, ACTION_LABELS, WarningController  # noqa: E402

LOG = logging.getLogger(__name__)


class DashboardPreview(IntEnum):
    MANUAL = 0
    CHARGING = 1
    VERIFIED_LIMIT = 2
    DISCHARGING = 3
    LOW = 4
    CRITICAL = 5
    FULL = 6
    UNAVAILABLE = 7


class GuardianWindow(Adw.ApplicationWindow):
    def __init__(self, application: "GuardianApplication") -> None:
        super().__init__(
            application=application, title=_("Guardian"), default_width=760, default_height=660
        )
        self.simulation = application.simulation
        self.host_integrations = application.host_integrations
        self.setting_preview = False
        self.background: MonitorClient | None = None
        self.syncing_background = False
        self.present_background_warning = application.present_background_warning
        self.preference_file = application.preference_file
        self.threshold = (
            DEFAULT_LOW_BATTERY_THRESHOLD
            if self.simulation
            else load_threshold(self.preference_file)
        )
        self.acknowledgment = (
            load_acknowledgment(self.preference_file) if not self.simulation else None
        )
        self.warning = WarningController(
            self,
            self._send_notification,
            self._withdraw_notification,
            self._simulate_power_action if self.simulation else None,
        )
        self.stack = Adw.ViewStack()
        toolbar = Adw.ToolbarView(content=self.stack)
        header = Adw.HeaderBar()
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)
        self.live = None
        if application.monitor is not None:
            live = LiveMonitor(application.monitor, self._publish_report)
            self.live = live
            refresh = Gtk.Button(
                icon_name="view-refresh-symbolic", tooltip_text=_("Refresh readings")
            )
            refresh.connect("clicked", lambda *_: live.refresh())
            header.pack_end(refresh)
        toolbar.add_top_bar(header)
        if self.simulation:
            title = _("Guardian — Simulation")
            self.set_title(title)
            toolbar.add_top_bar(Adw.Banner(title=_("Simulated battery readings"), revealed=True))
        else:
            title = _("Guardian")
        self.bottom_switcher = Adw.ViewSwitcherBar(stack=self.stack)
        toolbar.add_bottom_bar(self.bottom_switcher)
        self.toasts = Adw.ToastOverlay(child=toolbar)
        self.set_content(self.toasts)
        breakpoint = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 600sp"))
        breakpoint.add_setter(self.bottom_switcher, "reveal", True)
        breakpoint.add_setter(header, "title-widget", Adw.WindowTitle(title=title))
        self.add_breakpoint(breakpoint)

        self.pages = {}
        for name, title, icon in (
            ("dashboard", _("Dashboard"), "battery-good-symbolic"),
            ("protection", _("Protection"), "security-high-symbolic"),
            ("settings", _("Settings"), "preferences-system-symbolic"),
        ):
            page = Adw.PreferencesPage()
            self.stack.add_titled_with_icon(page, name, title, icon)
            self.pages[name] = page

        self.report: Report | None = None
        self.summaries: dict[str, BatterySummary] = {}
        self.diagnostics: Adw.Dialog | None = None
        self.dashboard_empty = Adw.PreferencesGroup()
        self.dashboard_message = Gtk.Label(
            label=_("Reading battery information…"), wrap=True, css_classes=["dim-label"]
        )
        empty_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        empty_icon = Gtk.Image.new_from_icon_name("battery-missing-symbolic")
        empty_icon.set_pixel_size(36)
        empty_content.append(empty_icon)
        empty_content.append(self.dashboard_message)
        self.dashboard_empty.add(empty_content)
        self.pages["dashboard"].add(self.dashboard_empty)
        self.dashboard_protection = Adw.PreferencesGroup()
        self.protection_link = Adw.ActionRow(
            title=_("Live alert settings"), activatable=True, use_markup=False
        )
        self.protection_icon = Gtk.Image.new_from_icon_name("security-high-symbolic")
        self.protection_icon.set_pixel_size(26)
        self.protection_link.add_prefix(self.protection_icon)
        self.warning_link = Gtk.Button(
            label=_("View Warning"), valign=Gtk.Align.CENTER, visible=False
        )
        self.warning_link.connect("clicked", application._show_warning)
        self.protection_link.add_suffix(self.warning_link)
        self.protection_link.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
        self.protection_link.connect(
            "activated", lambda *_: self.stack.set_visible_child_name("protection")
        )
        self.dashboard_protection.add(self.protection_link)
        self.pages["dashboard"].add(self.dashboard_protection)
        self._build_protection()
        self._update_protection_status()
        self.charging_controls = ChargingControls(
            self.profile_picker.selected,
            simulation=self.simulation,
            live_call=call_charge if self.host_integrations else None,
        )
        self.charging_controls.connect(
            "notify::diagnostic-details", self._refresh_charging_diagnostics
        )
        if self.host_integrations:
            self.charging_controls.status.bind_property(
                "subtitle", self.profile_limit_status, "subtitle", GObject.BindingFlags.SYNC_CREATE
            )
            for property_name in ("label", "sensitive"):
                self.charging_controls.apply.bind_property(
                    property_name,
                    self.profile_apply,
                    property_name,
                    GObject.BindingFlags.SYNC_CREATE,
                )
            self.profile_apply.connect(
                "clicked", lambda *_: self.charging_controls.apply.emit("clicked")
            )
            for property_name in ("title", "visible"):
                self.charging_controls.message.bind_property(
                    property_name,
                    self.profile_limit_message,
                    property_name,
                    GObject.BindingFlags.SYNC_CREATE,
                )
        self.profile_picker.check_change = self._check_profile_change
        self.pages["dashboard"].add(self.charging_controls)
        self.simulation_refresh = 0
        if self.simulation:
            self.charging_controls.connect("mode-changed", self._schedule_simulation_refresh)
        self._build_settings()
        if self.host_integrations:
            self.background = MonitorClient(self._background_changed)
            self._background_changed()
        self.connect("close-request", self._close)
        if self.live is not None:
            self.live.start()
        else:
            self._simulate()

    def _build_settings(self) -> None:
        group = Adw.PreferencesGroup()
        if self.live is not None:
            pause = Adw.SwitchRow(
                title=_("Pause automatic updates"),
                subtitle=_("Guardian still checks external power while a warning is pending."),
            )
            pause.connect("notify::active", self._pause_updates)
            group.add(pause)
        diagnostics = Adw.ButtonRow(title=_("Hardware Diagnostics"))
        diagnostics.connect("activated", self._show_diagnostics)
        group.add(diagnostics)
        about = Adw.ButtonRow(title=_("About Guardian"))
        about.connect("activated", self._show_about)
        group.add(about)
        self.pages["settings"].add(group)
        if self.simulation:
            self._simulation_settings()

    def _show_about(self, _row) -> None:
        build = self.get_application().build
        dialog = Adw.AboutDialog(
            application_name=_("Guardian"),
            application_icon=APPLICATION_ID,
            developer_name="Karbaal",
            version=build.version or _("Unavailable"),
            license_type=Gtk.License.GPL_3_0,
            website="https://github.com/Karbaal",
            comments="\n".join(
                (
                    _("Laptop battery monitoring and protection for Fedora."),
                    _("RPM release: %s") % (build.rpm_release or _("Unavailable")),
                    _("Build commit: %s") % (build.commit or _("Unavailable")),
                    _("Operating system: %s") % operating_system(),
                )
            ),
            debug_info=version_diagnostics(build),
            debug_info_filename="guardian-build.txt",
        )
        dialog.present(self)

    def _build_protection(self) -> None:
        path = self.preference_file.with_name(
            "simulation-profiles.json" if self.simulation else "profiles.json"
        )
        self.profile_picker = ProfilePicker(
            path,
            simulation=self.simulation,
            defaults=ProfileLibrary() if self.simulation else live_defaults(self.preference_file),
        )
        self.threshold = self.profile_picker.selected.warning
        if self.acknowledgment is not None:
            self.acknowledgment = self.profile_picker.selected.acknowledgment
        self.profile_picker.connect("profile-changed", self._preview_profile_changed)
        self.pages["protection"].add(self.profile_picker)
        self._notification_settings()
        group = Adw.PreferencesGroup()
        self.profile_limit_status = Adw.ActionRow(
            title=_("Selected charge limit"), use_markup=False, visible=self.host_integrations
        )
        self.profile_apply = Gtk.Button(valign=Gtk.Align.CENTER)
        self.profile_limit_status.add_suffix(self.profile_apply)
        group.add(self.profile_limit_status)
        self.profile_limit_message = Adw.ActionRow(use_markup=False, visible=False)
        group.add(self.profile_limit_message)
        advanced = Adw.ExpanderRow(title=_("Advanced settings"))
        self.background_switch = Adw.SwitchRow(
            title=_("Background monitoring"),
            subtitle=_("Alerts run while Guardian is open"),
            sensitive=self.host_integrations,
        )
        self.background_switch.connect("notify::active", self._toggle_background)
        advanced.add_row(self.background_switch)
        self.action_status = Adw.ActionRow(title=_("Protective action"), use_markup=False)
        self.action_status.set_visible(not self.simulation)
        advanced.add_row(self.action_status)
        group.add(advanced)
        self.pages["protection"].add(group)

    def _toggle_background(self, row, _) -> None:
        if self.background is not None and not self.syncing_background:
            self.background.set_enabled(row.get_active())
            self._background_changed()

    def _background_changed(self) -> None:
        if self.background is None:
            return
        service = self.background
        self.syncing_background = True
        self.background_switch.set_active(service.enabled)
        self.background_switch.set_sensitive(service.systemctl is None)
        self.syncing_background = False
        self.background_switch.set_subtitle(service.error or self._background_status())
        self.warning_link.set_visible(bool(service.owner and service.status.get("visible")))
        if service.owner:
            self.warning.update_background(
                service.status,
                service.respond,
                present=self.present_background_warning,
            )
            if service.status:
                self.present_background_warning = False
        else:
            self.warning.leave_background()
            if self.report is not None and not service.enabled:
                self._check_alerts(self.report)
        self._update_protection_status()

    def _background_status(self) -> str:
        service = self.background
        if service is None:
            return _("Alerts run while Guardian is open")
        if not service.owner:
            return (
                _("Background monitor unavailable")
                if service.enabled
                else _("Background monitoring off")
            )
        states = {
            "active": _("Background monitor running"),
            "waiting": _("Background monitor waiting for readings"),
            "sleeping": _("Background monitor paused for sleep"),
            "configuration-error": _("Background profile could not be loaded"),
        }
        return states.get(service.status.get("monitor", ""), _("Connecting to background monitor"))

    def _check_profile_change(self, library: ProfileLibrary) -> str:
        current = self.profile_picker.selected
        if not self.simulation and (library.active.id, library.active.maximum) != (
            current.id,
            current.maximum,
        ):
            if self.charging_controls.live_busy:
                return _("Wait for the current charging request before changing profiles.")
            if self.charging_controls.live_status.get("override"):
                return _("Restore the charging override before choosing another limit.")
        return ""

    def _preview_profile_changed(self, _picker) -> None:
        profile = self.profile_picker.selected
        self.charging_controls.set_profile(profile)
        self.setting_preview = True
        self.alert_threshold.set_value(profile.warning)
        if self.acknowledgment is not None:
            self.acknowledgment = profile.acknowledgment
            self.acknowledgment_row.set_selected(
                list(ACKNOWLEDGMENTS).index(profile.acknowledgment)
            )
        self.setting_preview = False
        if self.simulation:
            if self.simulated_preview.get_selected() == DashboardPreview.VERIFIED_LIMIT:
                self._apply_simulated_preview()
            else:
                self._simulate()
        else:
            self._check_alerts(self.report)
            self._update_protection_status()

    def _pause_updates(self, row, _) -> None:
        if self.live is not None:
            self.live.set_paused(row.get_active())
            self._update_protection_status()

    def _update_protection_status(self) -> None:
        profile = self.profile_picker.selected
        self.protection_link.set_title(_(profile.name))
        self.protection_icon.set_from_icon_name(profile.icon)
        if self.live is not None and self.live.paused:
            status = _("Automatic updates paused")
        elif self.report is None or not self.report.batteries:
            status = _("Waiting for battery readings")
        elif not profile.notifications:
            status = _("Low-battery alerts off")
        else:
            status = _("Low-battery alerts at %(threshold)s%%") % {"threshold": self.threshold}
        if self.simulation:
            status = _("Active simulated profile · %(status)s") % {"status": status}
        if self.background is not None:
            status = f"{status} · {self._background_status()}"
            availability = self.background.status.get("message")
            if profile.action is PowerAction.NOTIFY:
                action_status = ACTION_LABELS[PowerAction.NOTIFY]
            elif not self.background.owner:
                action_status = _("Enable background monitoring to use power actions")
            elif availability:
                action_status = availability
            else:
                action_status = ACTION_LABELS[profile.action]
            self.action_status.set_subtitle(action_status)
        self.protection_link.set_subtitle(status)

    def _notification_settings(self) -> None:
        group = Adw.PreferencesGroup(title=_("Low-battery notifications"))
        self.alert_threshold = Adw.SpinRow.new_with_range(1, 100, 1)
        self.alert_threshold.set_title(_("Notify at or below (%)"))
        self.alert_threshold.set_subtitle(_("Alerts are active while Guardian is open."))
        self.alert_threshold.set_snap_to_ticks(True)
        self.alert_threshold.set_value(self.threshold)
        self.alert_threshold.set_visible(not self.simulation)
        self.alert_threshold.connect("notify::value", self._threshold_changed)
        group.add(self.alert_threshold)
        if self.acknowledgment is not None:
            self.acknowledgment_row = Adw.ComboRow(
                title=_("Acknowledgment"),
                model=Gtk.StringList.new(list(ACKNOWLEDGMENTS.values())),
                selected=list(ACKNOWLEDGMENTS).index(self.acknowledgment),
            )
            self.acknowledgment_row.connect("notify::selected", self._acknowledgment_changed)
            group.add(self.acknowledgment_row)
        else:
            preview = Adw.ButtonRow(title=_("Preview Low-Battery Warning"))
            preview.connect("activated", self._preview_warning)
            group.add(preview)
        self.test_notification = Adw.ButtonRow(title=_("Test Notification"))
        self.test_notification.connect("activated", self._test_notification)
        group.add(self.test_notification)
        self.preference_error = Adw.ActionRow(title=_("Could not save notification preference"))
        self.preference_error.set_visible(False)
        group.add(self.preference_error)
        self.pages["protection"].add(group)

    def _acknowledgment_changed(self, row, _) -> None:
        if self.setting_preview:
            return
        mode = list(ACKNOWLEDGMENTS)[row.get_selected()]
        profile = self.profile_picker.selected
        if not self.profile_picker._update(
            self.profile_picker.library.save(
                replace(profile, acknowledgment=mode, automatic_fallback=False)
            ),
            rebuild=False,
        ):
            self.setting_preview = True
            row.set_selected(
                list(ACKNOWLEDGMENTS).index(self.profile_picker.selected.acknowledgment)
            )
            self.setting_preview = False
            return
        try:
            save_acknowledgment(self.preference_file, mode)
        except OSError:
            LOG.warning("acknowledgment_save_failed", exc_info=True)
            self.preference_error.set_visible(True)
        else:
            self.preference_error.set_visible(False)
        self._check_alerts(self.report)

    def _preview_warning(self, _row) -> None:
        if not self.profile_picker.selected.notifications:
            self.toasts.add_toast(
                Adw.Toast(title=_("Enable low-battery notifications in this profile."))
            )
            return
        self.warning.clear()
        self.setting_preview = True
        self.simulated_preview.set_selected(DashboardPreview.MANUAL)
        self.simulated_state.set_selected(0)
        self.simulated_charge.set_value(min(self.threshold, 20))
        self.simulated_ac.set_active(False)
        self.simulated_unavailable.set_active(False)
        self.setting_preview = False
        self._simulate()

    def _threshold_changed(self, row, _) -> None:
        self.threshold = round(row.get_value())
        self._update_protection_status()
        if not self.simulation and not self.setting_preview:
            profile = self.profile_picker.selected
            if not self.profile_picker._update(
                self.profile_picker.library.save(
                    replace(profile, warning=self.threshold, automatic_fallback=False)
                ),
                focus=False,
            ):
                self.setting_preview = True
                row.set_value(self.profile_picker.selected.warning)
                self.setting_preview = False
                return
            try:
                save_threshold(self.preference_file, self.threshold)
            except OSError:
                LOG.warning("notification_preferences_save_failed", exc_info=True)
                self.preference_error.set_visible(True)
            else:
                self.preference_error.set_visible(False)
        if self.simulation and not self.setting_preview and self.report is not None:
            self._check_alerts(self.report)
            self.render(self.report)
        elif self.live is not None and not self.live.paused:
            self.live.refresh()

    def _simulation_settings(self) -> None:
        group = Adw.PreferencesGroup(
            title=_("Developer Mode"), description=_("Simulated battery readings")
        )
        self.simulated_preview = Adw.ComboRow(
            title=_("Dashboard preview"),
            model=Gtk.StringList.new(
                [
                    _("Manual readings"),
                    _("Charging"),
                    _("Verified charge limit"),
                    _("Discharging"),
                    _("Low battery"),
                    _("Critical battery"),
                    _("Fully charged"),
                    _("Battery unavailable"),
                ]
            ),
        )
        group.add(self.simulated_preview)
        manual = Adw.ExpanderRow(title=_("Adjust simulated readings"))
        self.simulated_charge = Adw.SpinRow.new_with_range(0, 100, 1)
        self.simulated_charge.set_title(_("Simulated charge (%)"))
        self.simulated_charge.set_snap_to_ticks(True)
        self.simulated_charge.set_value(21)
        manual.add_row(self.simulated_charge)
        self.simulated_states = ("Discharging", "Charging", "Full", "Not charging")
        self.simulated_state = Adw.ComboRow(
            title=_("Simulated battery state"),
            model=Gtk.StringList.new([_(state) for state in self.simulated_states]),
        )
        manual.add_row(self.simulated_state)
        self.simulated_ac = Adw.SwitchRow(title=_("Simulated AC power connected"))
        manual.add_row(self.simulated_ac)
        self.simulated_verified = Adw.SwitchRow(title=_("Simulated limit verification"))
        manual.add_row(self.simulated_verified)
        self.simulated_unavailable = Adw.SwitchRow(title=_("Battery readings unavailable"))
        manual.add_row(self.simulated_unavailable)
        self.setting_preview = False
        for row, prop in (
            (self.simulated_charge, "value"),
            (self.simulated_state, "selected"),
            (self.simulated_ac, "active"),
            (self.simulated_verified, "active"),
            (self.simulated_unavailable, "active"),
        ):
            row.connect(f"notify::{prop}", self._manual_simulation_changed)
        self.simulated_preview.connect("notify::selected", self._apply_simulated_preview)
        group.add(manual)
        capabilities = Adw.ExpanderRow(title=_("Simulated charging hardware"))
        self.simulated_pause = Adw.SwitchRow(title=_("Supports pause and resume"), active=True)
        self.simulated_pause.connect("notify::active", self._simulated_capabilities_changed)
        capabilities.add_row(self.simulated_pause)
        self.simulated_full = Adw.SwitchRow(title=_("Supports a 100% target"), active=True)
        self.simulated_full.connect("notify::active", self._simulated_capabilities_changed)
        capabilities.add_row(self.simulated_full)
        fail_readback = Adw.ButtonRow(title=_("Fail Next Charging Readback"))
        fail_readback.connect("activated", self._fail_simulated_readback)
        capabilities.add_row(fail_readback)
        group.add(capabilities)
        self.pages["settings"].add(group)

    def _simulated_capabilities_changed(self, *_args) -> None:
        self.charging_controls.allow_pause = self.simulated_pause.get_active()
        self.charging_controls.allow_full = self.simulated_full.get_active()
        self.charging_controls.update(self.report)

    def _fail_simulated_readback(self, _row) -> None:
        if self.charging_controls.charger is not None:
            self.charging_controls.charger.fail_next = True

    def _manual_simulation_changed(self, *_args) -> None:
        if not self.setting_preview:
            self.simulated_preview.set_selected(DashboardPreview.MANUAL)
            self._simulate()

    def _apply_simulated_preview(self, *_args) -> None:
        preview = DashboardPreview(self.simulated_preview.get_selected())
        if preview is DashboardPreview.MANUAL:
            return
        observed = self.charging_controls.observed
        maximum = observed.maximum if observed else self.profile_picker.selected.maximum
        percentage, state, ac = {
            DashboardPreview.CHARGING: (42, 1, True),
            DashboardPreview.VERIFIED_LIMIT: (maximum, 3, True),
            DashboardPreview.DISCHARGING: (60, 0, False),
            DashboardPreview.LOW: (max(6, min(self.threshold, 20)), 0, False),
            DashboardPreview.CRITICAL: (5, 0, False),
            DashboardPreview.FULL: (100, 2, True),
            DashboardPreview.UNAVAILABLE: (0, 0, False),
        }[preview]
        self.setting_preview = True
        self.simulated_charge.set_value(percentage)
        self.simulated_state.set_selected(state)
        self.simulated_ac.set_active(ac)
        self.simulated_verified.set_active(preview is DashboardPreview.VERIFIED_LIMIT)
        self.simulated_unavailable.set_active(preview is DashboardPreview.UNAVAILABLE)
        self.setting_preview = False
        self._simulate()

    def _schedule_simulation_refresh(self, _controls) -> None:
        if not self.simulation_refresh:
            self.simulation_refresh = GLib.idle_add(self._refresh_simulation)

    def _refresh_simulation(self) -> bool:
        self.simulation_refresh = 0
        self._simulate()
        return GLib.SOURCE_REMOVE

    def _simulate(self) -> None:
        state = self.simulated_states[self.simulated_state.get_selected()]
        observed = self.charging_controls.observed
        if (
            observed is not None
            and observed.mode is ChargingMode.PAUSED
            and self.simulated_ac.get_active()
            and state == "Charging"
        ):
            state = "Not charging"
        battery = Battery(
            _("Simulated battery"),
            {
                "percentage": round(self.simulated_charge.get_value()),
                "state": state,
                "power_W": {"Discharging": 7.4, "Charging": 23.8}.get(state, 0),
                "health": 92,
                "full_Wh": 46,
                "design_Wh": 50,
                "cycles": 120,
            },
        )
        unavailable = self.simulated_unavailable.get_active()
        self._publish_report(
            Report(
                datetime.now(UTC),
                {} if unavailable else {battery.name: {Source.SIMULATED: battery}},
                self.simulated_ac.get_active(),
                Source.SIMULATED,
                {Source.SIMULATED: _("Battery readings unavailable")} if unavailable else {},
            )
        )

    def _send_notification(
        self, identifier: str, title: str, body: str, show_warning: bool = False
    ) -> None:
        if self.simulation:
            identifier = f"simulation-{identifier}"
            title = _("Simulation: %(title)s") % {"title": title}
        notification = Gio.Notification.new(title)
        notification.set_body(body)
        notification.set_icon(Gio.ThemedIcon.new("battery-low-symbolic"))
        if show_warning and not self.simulation:
            notification.set_default_action("app.show-low-battery-warning")
        self.get_application().send_notification(identifier, notification)

    def _withdraw_notification(self, identifier: str) -> None:
        if self.simulation:
            identifier = f"simulation-{identifier}"
        self.get_application().withdraw_notification(identifier)

    def _simulate_power_action(self, action: PowerAction, automatic: bool) -> None:
        message = (
            _("Simulated countdown action: %(action)s")
            if automatic
            else _("Simulated action: %(action)s")
        )
        self.toasts.add_toast(Adw.Toast(title=message % {"action": ACTION_LABELS[action]}))

    def _test_notification(self, _row) -> None:
        self._send_notification(
            "test-battery-alert",
            _("Guardian test notification"),
            _("Low-battery alert threshold: %(threshold)s%%.") % {"threshold": self.threshold},
        )

    def _check_alerts(self, report: Report | None) -> None:
        if self.background is not None and (self.background.owner or self.background.enabled):
            if self.live is not None:
                self.live.warning_pending = False
            return
        profile = self.profile_picker.selected
        if self.simulation:
            policy = WarningPolicy(
                _(profile.name),
                self.threshold,
                profile.acknowledgment,
                profile.action,
                profile.timeout,
                profile.automatic_fallback,
            )
        elif self.acknowledgment is not None:
            policy = WarningPolicy(_(profile.name), self.threshold, self.acknowledgment)
        else:
            return
        self.warning.update(report, policy, enabled=profile.notifications)
        if self.live is not None:
            self.live.warning_pending = (
                self.warning.state.active and not self.warning.state.acknowledged
            )

    def _publish_report(self, report: Report | None) -> None:
        self._check_alerts(report)
        self.render(report)

    def _close(self, *args) -> bool:
        self.warning.clear()
        if self.background is not None:
            self.background.close()
        self.charging_controls.close()
        if self.simulation_refresh:
            GLib.source_remove(self.simulation_refresh)
            self.simulation_refresh = 0
        if self.live is not None:
            self.live.close()
        return False

    def render(self, report: Report | None) -> None:
        previous = self.report
        self.report = report
        batteries = report.batteries if report else {}
        dashboard = self.pages["dashboard"]
        self.charging_controls.update(report)
        if self.summaries.keys() != batteries.keys():
            dashboard.remove(self.dashboard_protection)
            dashboard.remove(self.charging_controls)
            for summary in self.summaries.values():
                dashboard.remove(summary)
            self.summaries = {}
            for name in batteries:
                summary = BatterySummary()
                if len(batteries) > 1:
                    summary.set_title(name)
                dashboard.add(summary)
                self.summaries[name] = summary
            dashboard.add(self.dashboard_protection)
            dashboard.add(self.charging_controls)
        observed = self.charging_controls.observed
        for name, sources in batteries.items():
            simulated_limit = (
                observed.maximum
                if observed is not None
                and observed.mode is not ChargingMode.PAUSED
                and Source.SIMULATED in sources
                and report is not None
                and report.external_power is True
                and self.simulated_verified.get_active()
                else None
            )
            self.summaries[name].update(sources, self.threshold, simulated_limit)

        self.dashboard_empty.set_visible(not batteries)
        if not batteries:
            self.dashboard_message.set_label(
                _("Battery readings unavailable")
                if report is None or report.issues
                else _("No system battery detected")
            )
        self._update_protection_status()
        if self.diagnostics is not None and report != previous:
            self._refresh_diagnostics()

    def _show_diagnostics(self, _row) -> None:
        if self.diagnostics is not None:
            return
        self.diagnostics = Adw.Dialog(
            title=_("Hardware Diagnostics"), content_width=580, content_height=640
        )
        self.diagnostics.connect("closed", self._diagnostics_closed)
        self.diagnostics_page = Adw.PreferencesPage()
        self.diagnostics_groups: list[Adw.PreferencesGroup] = []
        self.diagnostic_sources: dict[str, Adw.ExpanderRow] = {}
        self.diagnostics_summary = Adw.PreferencesGroup()
        self.external_power = Adw.ActionRow(title=_("External power"), use_markup=False)
        self.last_updated = Adw.ActionRow(title=_("Last updated"), use_markup=False)
        self.diagnostics_summary.add(self.external_power)
        self.diagnostics_summary.add(self.last_updated)
        self.diagnostics_summary.add(
            Adw.ActionRow(
                title=_("Application versions"),
                subtitle=version_diagnostics(self.get_application().build),
                use_markup=False,
            )
        )
        self.diagnostics_page.add(self.diagnostics_summary)
        self.charging_diagnostics = Adw.PreferencesGroup()
        self.charging_diagnostic_row = Adw.ActionRow(
            title=_("Charging service details"), use_markup=False
        )
        self.charging_diagnostics.add(self.charging_diagnostic_row)
        self.diagnostics_page.add(self.charging_diagnostics)
        self._refresh_charging_diagnostics()
        toolbar = Adw.ToolbarView(content=self.diagnostics_page)
        toolbar.add_top_bar(Adw.HeaderBar())
        self.diagnostics.set_child(toolbar)
        self.diagnostics_evidence: tuple | None = None
        self._refresh_diagnostics()
        self.diagnostics.present(self)

    def _diagnostics_closed(self, _dialog) -> None:
        self.diagnostics = None
        self.diagnostics_groups.clear()
        self.diagnostic_sources.clear()

    def _refresh_charging_diagnostics(self, *_args) -> None:
        if self.diagnostics is not None:
            detail = self.charging_controls.diagnostic_details
            self.charging_diagnostic_row.set_subtitle(detail)
            self.charging_diagnostics.set_visible(bool(detail))

    def _refresh_diagnostics(self) -> None:
        report = self.report
        self.diagnostics_summary.set_visible(report is not None)
        if report is not None:
            self.external_power.set_subtitle(external(report))
            self.last_updated.set_subtitle(report.observed_at.astimezone().strftime("%X"))
        evidence = (
            [
                (name, threshold_rows(battery, report), metric_rows(battery))
                for name, battery in report.batteries.items()
            ]
            if report is not None
            else []
        )
        issues = (
            [(_(source), _(issue)) for source, issue in report.issues.items()]
            if report is not None
            else []
        )
        if not evidence and not issues:
            issues = [
                (
                    _("No system battery detected")
                    if report is not None
                    else _("Battery readings unavailable"),
                    "",
                )
            ]
        if self.diagnostics_evidence == (evidence, issues):
            return
        self.diagnostics_evidence = (evidence, issues)

        expanded = {name for name, row in self.diagnostic_sources.items() if row.get_expanded()}
        for group in self.diagnostics_groups:
            self.diagnostics_page.remove(group)
        self.diagnostics_groups.clear()
        self.diagnostic_sources.clear()
        for name, thresholds, metrics in evidence:
            group = Adw.PreferencesGroup(title=name)
            for label, value in thresholds:
                group.add(Adw.ActionRow(title=label, subtitle=value, use_markup=False))
            sources = Adw.ExpanderRow(title=_("Measurement Sources"), expanded=name in expanded)
            for label, value in metrics:
                sources.add_row(Adw.ActionRow(title=label, subtitle=value, use_markup=False))
            group.add(sources)
            self.diagnostics_page.add(group)
            self.diagnostics_groups.append(group)
            self.diagnostic_sources[name] = sources
        if issues:
            group = Adw.PreferencesGroup()
            for source, issue in issues:
                group.add(Adw.ActionRow(title=source, subtitle=issue, use_markup=False))
            self.diagnostics_page.add(group)
            self.diagnostics_groups.append(group)


class GuardianApplication(Adw.Application):
    def __init__(
        self,
        monitor: Monitor | None = None,
        *,
        simulation: bool = False,
        preference_file: Path | None = None,
    ) -> None:
        flags = (
            Gio.ApplicationFlags.NON_UNIQUE
            if simulation
            else Gio.ApplicationFlags.HANDLES_COMMAND_LINE
        )
        super().__init__(application_id=APPLICATION_ID, flags=flags)
        self.build = running_build()
        self.simulation = simulation
        self.present_background_warning = False
        if not simulation:
            self.add_main_option(
                "show-warning",
                0,
                GLib.OptionFlags.NONE,
                GLib.OptionArg.NONE,
                _("Open the current low-battery warning"),
                None,
            )
        self.host_integrations = not simulation and monitor is None
        self.preference_file = preference_file or preference_path()
        self.monitor = None if simulation else (monitor or Monitor(Fedora()))
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", self._quit)
        self.add_action(quit_action)
        warning_action = Gio.SimpleAction.new("show-low-battery-warning", None)
        warning_action.connect("activate", self._show_warning)
        self.add_action(warning_action)
        self.set_accels_for_action("app.quit", ["<Primary>q"])

    def _show_warning(self, *_args) -> None:
        window = next((w for w in self.get_windows() if isinstance(w, GuardianWindow)), None)
        if window is None:
            self.present_background_warning = True
            self.activate()
        elif window.background is not None and window.background.owner:
            window.present_background_warning = True
            window._background_changed()
        else:
            window.warning.present()

    def do_command_line(self, command_line) -> int:
        if command_line.get_options_dict().contains("show-warning"):
            self._show_warning()
        else:
            self.activate()
        return 0

    def _quit(self, *args) -> None:
        if window := self.get_active_window():
            window.close()
        self.quit()

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        if (display := Gdk.Display.get_default()) is not None:
            provider = Gtk.CssProvider()
            Gtk.IconTheme.get_for_display(display).add_search_path(
                str(Path(__file__).with_name("icons"))
            )
            provider.load_from_string(DASHBOARD_CSS + PROFILE_CSS)
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )

    def do_activate(self) -> None:
        window = self.get_active_window() or GuardianWindow(self)
        self.present_background_warning = False
        window.present()


def main() -> int:
    return int(GuardianApplication().run(None))
