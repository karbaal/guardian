# SPDX-License-Identifier: GPL-3.0-or-later
"""Battery summaries for the GTK dashboard."""

from collections.abc import Mapping
from gettext import gettext as _

from gi.repository import Adw, Gtk

from .core import Battery, Source, display_measurements, number
from .presentation import METRICS

DETAIL_PRECISION = {
    "energy_Wh": 1,
    "full_Wh": 1,
    "design_Wh": 1,
    "full_Ah": 2,
    "design_Ah": 2,
    "cycles": 0,
}

DASHBOARD_CSS = """
.guardian-battery-case {
  border: 2px solid currentColor;
  border-radius: 14px;
  padding: 6px;
}
.guardian-battery-tip {
  background: currentColor;
  border-radius: 0 3px 3px 0;
  min-width: 7px;
  min-height: 22px;
}
.guardian-battery-case trough,
.guardian-battery-case progress {
  min-height: 43px;
  border-radius: 6px;
}
.guardian-measurement-card { padding: 10px 12px; }
.guardian-battery-percentage { font-size: 2.5em; }
.guardian-battery-positive progress { background: @success_bg_color; }
.guardian-battery-low progress { background: @warning_bg_color; }
.guardian-battery-critical progress { background: @error_bg_color; }
"""


def battery_status(
    percentage: float | None,
    state: object,
    warning: int,
    verified_limit: int | None,
) -> tuple[str, str, str]:
    if percentage is None:
        return _("Battery unavailable"), "battery-missing-symbolic", ""
    if state == "Charging":
        return _("Charging"), "battery-good-charging-symbolic", ""
    if state == "Full":
        return _("Fully charged"), "battery-full-charged-symbolic", "positive"
    if state == "Not charging" and verified_limit is not None and percentage >= verified_limit:
        return (
            _("Charge limit reached · Verified in simulation"),
            "object-select-symbolic",
            "positive",
        )
    if state == "Discharging":
        if percentage <= 5:
            return _("Critical battery"), "battery-action-symbolic", "critical"
        if percentage <= warning:
            return _("Low battery"), "battery-low-symbolic", "low"
        return _("Discharging"), "battery-good-symbolic", ""
    if state == "Not charging":
        return _("Not charging"), "media-playback-pause-symbolic", ""
    return _("Charging status unavailable"), "dialog-question-symbolic", ""


def _value_row(title: str) -> tuple[Adw.ActionRow, Gtk.Label]:
    row = Adw.ActionRow(title=title, use_markup=False)
    label = Gtk.Label(css_classes=["numeric"], valign=Gtk.Align.CENTER)
    row.add_suffix(label)
    return row, label


class MetricCard(Gtk.Box):
    def __init__(self, title: str) -> None:
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=4,
            css_classes=["card", "guardian-measurement-card"],
        )
        self.label = Gtk.Label(label=title, wrap=True, xalign=0, css_classes=["caption"])
        self.value = Gtk.Label(xalign=0, css_classes=["title-3", "numeric"])
        self.append(self.label)
        self.append(self.value)


class BatterySummary(Adw.PreferencesGroup):
    def __init__(self) -> None:
        super().__init__()
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, css_classes=["card"])
        hero_content = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=6, halign=Gtk.Align.CENTER
        )
        hero_content.set_margin_top(18)
        hero_content.set_margin_bottom(18)
        hero.append(hero_content)

        self.indicator = Gtk.ProgressBar(width_request=196)
        self.indicator.update_property([Gtk.AccessibleProperty.LABEL], [_("Battery charge")])
        case = Gtk.Box(css_classes=["guardian-battery-case"])
        case.append(self.indicator)
        self.battery_graphic = Gtk.Box(halign=Gtk.Align.CENTER)
        self.battery_graphic.set_margin_bottom(6)
        self.battery_graphic.append(case)
        self.battery_graphic.append(
            Gtk.Box(valign=Gtk.Align.CENTER, css_classes=["guardian-battery-tip"])
        )
        hero_content.append(self.battery_graphic)

        self.percentage = Gtk.Label(
            css_classes=["title-1", "numeric", "guardian-battery-percentage"]
        )
        self.status = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=32)
        self.status_icon = Gtk.Image(pixel_size=20)
        status_row = Gtk.Box(spacing=6, halign=Gtk.Align.CENTER)
        status_row.append(self.status_icon)
        status_row.append(self.status)
        hero_content.append(self.percentage)
        hero_content.append(status_row)
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.append(hero)
        cards = Gtk.Box(homogeneous=True, spacing=10)
        self.health_card = MetricCard(_("Battery health"))
        self.power_card = MetricCard(_("Power"))
        cards.append(self.health_card)
        cards.append(self.power_card)
        content.append(cards)
        details_group = Adw.PreferencesGroup()
        content.append(details_group)
        self.add(content)

        self.details = Adw.ExpanderRow(title=_("Battery Details"))
        self.detail_rows = {}
        for key in DETAIL_PRECISION:
            row, value = _value_row(METRICS[key][0])
            self.details.add_row(row)
            self.detail_rows[key] = (row, value)
        details_group.add(self.details)

    def update(
        self, sources: Mapping[Source, Battery], warning: int, simulated_limit: int | None
    ) -> None:
        readings = display_measurements(sources)
        percentage = number(readings.get("percentage", (None,))[0], 100)
        state = readings.get("state", (None,))[0]
        label, icon, tone = battery_status(percentage, state, warning, simulated_limit)
        self.battery_graphic.set_visible(percentage is not None)
        self.percentage.set_visible(percentage is not None)
        if percentage is not None:
            self.percentage.set_label(f"{percentage:.0f}%")
            self.indicator.set_fraction(percentage / 100)
            self.indicator.set_css_classes([f"guardian-battery-{tone}"] if tone else [])
        self.status.set_label(label)
        self.status_icon.set_from_icon_name(icon)
        health = number(readings.get("health", (None,))[0])
        self.health_card.set_visible(health is not None)
        if health is not None:
            self.health_card.value.set_label(f"{health:.0f}%")
        power = number(readings.get("power_W", (None,))[0])
        self.power_card.set_visible(power is not None)
        if power is not None:
            self.power_card.label.set_label(
                _("Charging power")
                if state == "Charging"
                else _("Power draw")
                if state == "Discharging"
                else _("Power")
            )
            self.power_card.value.set_label(f"{power:.1f}".removesuffix(".0") + " W")

        for key, (row, label) in self.detail_rows.items():
            value = number(readings.get(key, (None,))[0])
            row.set_visible(value is not None)
            if value is not None:
                label.set_label(f"{value:.{DETAIL_PRECISION[key]}f}{METRICS[key][1]}")
        self.details.set_visible(any(row.get_visible() for row, _ in self.detail_rows.values()))
