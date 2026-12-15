# SPDX-License-Identifier: GPL-3.0-or-later
"""Low-battery notification policy, independent of the desktop."""

from .core import Report, measurements, number

DEFAULT_LOW_BATTERY_THRESHOLD = 20


class LowBatteryAlerts:
    def __init__(self) -> None:
        self.notified: set[str] = set()

    def update(self, report: Report, threshold: int) -> list[tuple[str, float]]:
        if report.external_power is True:
            self.notified.clear()
            return []

        alerts = []
        for name, sources in report.batteries.items():
            readings = measurements(sources)
            percentage = number(readings.get("percentage", (None, None))[0], 100)
            if percentage is None:
                continue
            if percentage > threshold:
                self.notified.discard(name)
                continue
            if (
                readings.get("state", (None, None))[0] == "Discharging"
                and name not in self.notified
            ):
                self.notified.add(name)
                alerts.append((name, percentage))
        return alerts
