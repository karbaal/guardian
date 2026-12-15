# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Libadwaita desktop application."""

from gettext import gettext as _

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402

from .core import Report  # noqa: E402
from .fedora import Fedora  # noqa: E402
from .identity import APPLICATION_ID  # noqa: E402
from .live import LiveMonitor  # noqa: E402
from .presentation import external, metric_rows, threshold_rows  # noqa: E402
from .services import Monitor  # noqa: E402


class GuardianWindow(Adw.ApplicationWindow):
    def __init__(self, application, monitor: Monitor) -> None:
        super().__init__(
            application=application, title=_("Guardian"), default_width=820, default_height=680
        )
        self.stack = Adw.ViewStack()
        toolbar = Adw.ToolbarView(content=self.stack)
        header = Adw.HeaderBar()
        switcher = Adw.ViewSwitcher(stack=self.stack, policy=Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)
        self.live = LiveMonitor(monitor, self.render)
        refresh = Gtk.Button(icon_name="view-refresh-symbolic", tooltip_text=_("Refresh readings"))
        refresh.connect("clicked", lambda *_: self.live.refresh())
        header.pack_end(refresh)
        toolbar.add_top_bar(header)
        bottom = Adw.ViewSwitcherBar(stack=self.stack)
        toolbar.add_bottom_bar(bottom)
        self.set_content(toolbar)
        breakpoint = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 700sp"))
        breakpoint.add_setter(bottom, "reveal", True)
        breakpoint.add_setter(header, "title-widget", Adw.WindowTitle(title=_("Guardian")))
        self.add_breakpoint(breakpoint)

        self.pages = {}
        for name, title, icon in (
            ("dashboard", _("Dashboard"), "battery-good-symbolic"),
            ("battery", _("Battery Information"), "dialog-information-symbolic"),
            ("compatibility", _("Hardware Compatibility"), "computer-symbolic"),
            ("settings", _("Settings"), "preferences-system-symbolic"),
        ):
            page = Adw.PreferencesPage()
            self.stack.add_titled_with_icon(page, name, title, icon)
            self.pages[name] = page
        self.groups: dict[str, list] = {name: [] for name in self.pages}
        self.report: Report | None = None
        self.show_sources = True
        self.settings()
        for name in ("dashboard", "battery", "compatibility"):
            self.group(name, _("Reading battery information"))
        self.connect("close-request", self._close)
        self.live.start()

    def group(self, page: str, title: str, rows=()) -> None:
        group = Adw.PreferencesGroup(title=title)
        for label, value in rows:
            group.add(Adw.ActionRow(title=label, subtitle=value, use_markup=False))
        self.pages[page].add(group)
        self.groups[page].append(group)

    def settings(self) -> None:
        group = Adw.PreferencesGroup(title=_("This session"))
        pause = Adw.SwitchRow(title=_("Pause automatic updates"))
        pause.connect("notify::active", lambda row, _: self.live.set_paused(row.get_active()))
        group.add(pause)
        sources = Adw.SwitchRow(title=_("Show measurement sources"), active=True)
        sources.connect("notify::active", self._toggle_sources)
        group.add(sources)
        self.pages["settings"].add(group)
        self.group(
            "settings",
            _("About Guardian"),
            [
                (_("Karbaal Guardian"), _("Read-only Fedora battery monitoring")),
            ],
        )

    def _toggle_sources(self, row, _) -> None:
        self.show_sources = row.get_active()
        if self.report:
            self.render(self.report)

    def _close(self, *args) -> bool:
        self.live.close()
        return False

    def render(self, report: Report | None) -> None:
        self.report = report
        for name in ("dashboard", "battery", "compatibility"):
            for group in self.groups[name]:
                self.pages[name].remove(group)
            self.groups[name].clear()
            if report is None:
                self.group(name, _("Battery information unavailable"))
            elif not report.batteries:
                message = (
                    _("Battery readings unavailable")
                    if report.issues
                    else _("No system battery detected")
                )
                self.group(name, message)
        if report is None:
            return
        self.group(
            "dashboard",
            _("Power supply"),
            [
                (_("External power"), external(report)),
                (_("Last updated"), report.observed_at.astimezone().strftime("%X")),
            ],
        )
        for name, readings in report.batteries.items():
            rows = metric_rows(readings, summary=True, sources=self.show_sources)
            self.group("dashboard", name, rows)
            self.group("battery", name, metric_rows(readings, sources=self.show_sources))
            self.group("compatibility", name, threshold_rows(readings, report))
        if report.issues:
            for name in ("dashboard", "battery", "compatibility"):
                self.group(
                    name,
                    _("Source availability"),
                    [(_(source), _(issue)) for source, issue in report.issues.items()],
                )


class GuardianApplication(Adw.Application):
    def __init__(self, monitor: Monitor | None = None) -> None:
        super().__init__(application_id=APPLICATION_ID)
        self.monitor = monitor or Monitor(Fedora())
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", self._quit)
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Primary>q"])

    def _quit(self, *args) -> None:
        if window := self.get_active_window():
            window.close()
        self.quit()

    def do_activate(self) -> None:
        window = self.get_active_window() or GuardianWindow(self, self.monitor)
        window.present()


def main() -> int:
    return int(GuardianApplication().run(None))
