# SPDX-License-Identifier: GPL-3.0-or-later
"""Formatting shared by the English CLI and the localizable desktop."""

from collections.abc import Mapping
from gettext import gettext as _

from .core import (
    Battery,
    Report,
    Source,
    Value,
    capability,
    display_measurements,
    threshold_conflict,
)

METRICS = {
    "percentage": (_("Charge"), "%"),
    "state": (_("Battery state"), ""),
    "power_W": (_("Power"), " W"),
    "health": (_("Estimated health"), "%"),
    "energy_Wh": (_("Current energy"), " Wh"),
    "full_Wh": (_("Full capacity"), " Wh"),
    "design_Wh": (_("Design capacity"), " Wh"),
    "full_Ah": (_("Full charge capacity"), " Ah"),
    "design_Ah": (_("Design charge capacity"), " Ah"),
    "cycles": (_("Charge cycles"), ""),
}


def display(value: Value | None, unit: str = "") -> str:
    if value is None:
        return _("Unavailable")
    if isinstance(value, bool):
        return _("Yes") if value else _("No")
    if isinstance(value, (int, float)):
        return f"{value:.5g}{unit}"
    return _(value)


def external(report: Report) -> str:
    value = display(report.external_power)
    return f"{value} ({report.external_power_source})" if report.external_power_source else value


def metric_rows(
    battery: Mapping[Source, Battery], *, summary: bool = False, sources: bool = True
) -> list[tuple[str, str]]:
    observed = display_measurements(battery)
    rows = []
    for key, (label, unit) in METRICS.items():
        if summary and key not in ("percentage", "state", "power_W", "health"):
            continue
        value, source = observed.get(key, (None, None))
        rendered = display(value, unit)
        if sources and source:
            rendered += f" ({_(source)})"
        rows.append((label, rendered))
    return rows


def threshold_rows(battery: Mapping[Source, Battery], report: Report) -> list[tuple[str, str]]:
    rows = [
        (_("Start threshold capability"), _(capability(battery, "start", report.issues))),
        (_("End threshold capability"), _(capability(battery, "end", report.issues))),
    ]
    for source, label in (
        (Source.SYSFS, _("Kernel-reported limits")),
        (Source.UPOWER, _("UPower settings")),
        (Source.UDEV, _("udev defaults")),
    ):
        observation = battery.get(source)
        if observation is None:
            rows.append((label, _("Unavailable")))
            continue
        limits = observation.thresholds
        start = display(limits.start, "%")
        end = display(limits.end, "%")
        rows.append((label, _("Start: %(start)s · End: %(end)s") % {"start": start, "end": end}))
        if source == Source.UPOWER:
            rows.append((_("UPower thresholds enabled"), display(limits.enabled)))
    if threshold_conflict(battery):
        rows.append((_("Source consistency"), _("Conflicting values")))
        rows.append(
            (
                _("Interpretation"),
                _("Configured limits can differ from kernel readings, including when inactive."),
            )
        )
    rows.append((_("Firmware enforcement"), _("Unknown")))
    return rows
