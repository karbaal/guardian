# SPDX-License-Identifier: GPL-3.0-or-later
"""Low-battery notification policy, independent of the desktop."""

from dataclasses import dataclass

from .core import Report, measurements, number
from .protection import AcknowledgmentMode, PowerAction

DEFAULT_LOW_BATTERY_THRESHOLD = 20
CONFIRMATION = "CONTINUE"
SNOOZE_SECONDS = 300


def _low_readings(report: Report, threshold: int) -> tuple[float | None, bool, bool]:
    low = []
    uncertain = not report.batteries and bool(report.issues)
    below = False
    for sources in report.batteries.values():
        readings = measurements(sources)
        percentage = number(readings.get("percentage", (None,))[0], 100)
        state = readings.get("state", (None,))[0]
        if percentage is None:
            uncertain = True
        elif percentage <= threshold:
            below = True
            if state in (None, "Unknown"):
                uncertain = True
            elif state == "Discharging":
                low.append(percentage)
    return min(low, default=None), uncertain, below


@dataclass(frozen=True)
class WarningPolicy:
    profile: str
    threshold: int
    acknowledgment: AcknowledgmentMode = AcknowledgmentMode.PERSISTENT
    action: PowerAction = PowerAction.NOTIFY
    timeout: int = 30
    automatic: bool = False


class LowBatteryWarning:
    """One warning for the current low-battery episode."""

    def __init__(self, *, background: bool = False) -> None:
        self.background = background
        self.auto_canceled = False
        self.active = False
        self.relevant = False
        self.policy: WarningPolicy | None = None
        self.acknowledged = False
        self.snoozed_until: float | None = None
        self.deadline: float | None = None
        self.percentage: float | None = None
        self.can_act = False

    def update(self, report: Report | None, policy: WarningPolicy, now: float) -> None:
        if report is not None and report.external_power is True:
            self.clear()
            return
        percentage, uncertain, below = (
            _low_readings(report, policy.threshold) if report else (None, True, False)
        )
        if not below and not uncertain:
            self.clear()
            return
        if policy != self.policy:
            if self.background:
                self.clear()
            else:
                self.deadline = None
        self.policy = policy
        self.percentage = percentage
        if percentage is not None or not uncertain:
            self.relevant = percentage is not None
        self.can_act = (
            report is not None
            and report.external_power is False
            and percentage is not None
            and policy.action is not PowerAction.NOTIFY
            and (not self.background or not uncertain)
        )
        if not self.can_act:
            self.deadline = None
        new_episode = not self.active and percentage is not None
        if new_episode:
            self.active = True
        if (
            self.deadline is None
            and self.can_act
            and policy.automatic
            and (
                (self.background and not self.auto_canceled and self.visible(now))
                or (new_episode and policy.acknowledgment is not AcknowledgmentMode.STANDARD)
            )
        ):
            self.deadline = now + policy.timeout

    def clear(self) -> None:
        self.active = self.relevant = self.acknowledged = self.can_act = self.auto_canceled = False
        self.deadline = self.snoozed_until = self.percentage = None

    def visible(self, now: float) -> bool:
        return (
            self.active
            and self.relevant
            and not self.acknowledged
            and (self.snoozed_until is None or now >= self.snoozed_until)
        )

    def acknowledge(self) -> None:
        self.acknowledged = True
        self.deadline = self.snoozed_until = None

    def snooze(self, now: float, seconds: int) -> None:
        self.snoozed_until = now + seconds
        self.deadline = None

    def take_action(self, now: float, *, automatic: bool) -> bool:
        if not self.can_act or not self.visible(now):
            return False
        if automatic and (self.deadline is None or now < self.deadline):
            return False
        self.acknowledge()
        return True
