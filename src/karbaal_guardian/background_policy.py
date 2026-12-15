# SPDX-License-Identifier: GPL-3.0-or-later
"""Background warning policy and dispatch claim, with injected system interfaces."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from .alerts import CONFIRMATION, SNOOZE_SECONDS, LowBatteryWarning, WarningPolicy, _low_readings
from .core import Report
from .protection import AcknowledgmentMode, PowerAction, Profile

MAX_SNAPSHOT_AGE = timedelta(seconds=20)


@dataclass(frozen=True)
class ActionAvailability:
    ready: bool
    reason: str = ""


class BackgroundProtection:
    def __init__(self) -> None:
        self.warning = LowBatteryWarning(background=True)
        self.episode = ""
        self.notice = ""
        self.profile: Profile | None = None
        self.report: Report | None = None
        self.availability = ActionAvailability(False)
        self.dispatched = False

    def update(
        self,
        report: Report | None,
        profile: Profile | None,
        availability: ActionAvailability,
        now: float,
    ) -> None:
        # A fresh reading after an extended gap starts a fresh full countdown.
        self.expire_stale()
        self.report = report
        self.availability = availability
        if profile != self.profile:
            self.warning.clear()
            self.episode = ""
            self.notice = ""
            self.dispatched = False
        self.profile = profile
        if profile is None or not profile.notifications:
            self.warning.clear()
            self.episode = ""
            return
        policy = WarningPolicy(
            profile.name,
            profile.warning,
            profile.acknowledgment,
            profile.action,
            profile.timeout,
            profile.automatic_fallback,
        )
        observed = report if self.fresh(report) else None
        if observed is not None and observed.external_conflicting:
            observed = replace(observed, external_power=True)
        state = self.warning
        original_deadline = state.deadline
        state.update(observed, policy, now)
        if not state.active:
            self.dispatched = False
            self.episode = ""
            self.notice = ""
        elif not self.episode:
            self.episode = uuid4().hex
        if not availability.ready or not self.safe_telemetry(observed):
            if original_deadline is not None:
                self.notice = availability.reason or "Waiting for confirmed battery and AC readings"
            state.deadline = None
            state.can_act = False
        elif availability.ready and self.notice and not self.dispatched:
            self.notice = ""
        if self.dispatched:
            state.deadline = None
            state.can_act = False

    @staticmethod
    def fresh(report: Report | None) -> bool:
        return bool(
            report is not None
            and timedelta() <= datetime.now(UTC) - report.observed_at <= MAX_SNAPSHOT_AGE
        )

    def safe_telemetry(self, report: Report | None) -> bool:
        if (
            report is None
            or self.profile is None
            or report.external_power is not False
            or report.external_conflicting
        ):
            return False
        # The display snapshot may prefer UPower. Its Fedora dispatch snapshot
        # additionally requires a direct, unambiguous reading from the kernel.
        percentage, uncertain, _ = _low_readings(report, self.profile.warning)
        return percentage is not None and not uncertain

    def suppress_dispatch(self) -> None:
        self.dispatched = True
        self.warning.can_act = False
        self.warning.deadline = None
        self.warning.auto_canceled = True

    def expire_stale(self) -> bool:
        if self.fresh(self.report) or (self.warning.deadline is None and not self.warning.can_act):
            return False
        self.interrupt()
        self.notice = "Waiting for confirmed battery and AC readings"
        return True

    def interrupt(self) -> None:
        self.warning.deadline = None
        self.warning.can_act = False
        self.report = None

    def respond(self, episode: str, action: str, phrase: str, now: float) -> None:
        state = self.warning
        if episode != self.episode or not state.visible(now) or self.profile is None:
            raise ValueError("This warning has expired")
        if (
            action in ("acknowledge", "snooze")
            and self.profile.acknowledgment is AcknowledgmentMode.STRICT
            and phrase.strip() != CONFIRMATION
        ):
            raise ValueError("Enter the confirmation phrase first")
        if action == "acknowledge":
            state.acknowledge()
        elif action == "snooze":
            state.snooze(now, SNOOZE_SECONDS)
        elif action == "cancel" and state.deadline is not None:
            state.auto_canceled = True
            state.deadline = None
        else:
            raise ValueError("Unknown or expired warning response")

    def execute(
        self,
        episode: str,
        now: float,
        *,
        automatic: bool,
        current_profile: Callable[[], Profile | None],
        snapshot: Callable[[], Report | None],
        available: Callable[[PowerAction], ActionAvailability],
        claim: Callable[[], bool],
        dispatch: Callable[[PowerAction], None],
    ) -> None:
        self.expire_stale()
        state = self.warning
        profile = current_profile()
        if (
            profile is None
            or profile != self.profile
            or not profile.notifications
            or profile.action is PowerAction.NOTIFY
            or episode != self.episode
            or not state.visible(now)
            or self.dispatched
            or not state.can_act
            or (
                automatic
                and (
                    not profile.automatic_fallback or state.deadline is None or now < state.deadline
                )
            )
        ):
            raise ValueError("This power action is no longer pending")
        availability = available(profile.action)
        report = snapshot()
        latest_profile = current_profile()
        self.update(report, latest_profile, availability, now)
        if profile != latest_profile:
            raise ValueError("Protection profile changed during the safety checks")
        if episode != self.episode or not self.warning.can_act:
            raise ValueError(availability.reason or "Battery or external power status changed")
        if not claim():
            self.suppress_dispatch()
            raise ValueError("Power action could not be claimed for this warning")
        self.suppress_dispatch()
        dispatch(profile.action)
        self.warning.acknowledge()

    def view(self, now: float) -> dict[str, str | bool | int | float]:
        state = self.warning
        policy = state.policy or WarningPolicy("", 20)
        return {
            "episode": self.episode,
            "profile": policy.profile,
            "threshold": policy.threshold,
            "acknowledgment": policy.acknowledgment.value,
            "action": policy.action.value,
            "percent": state.percentage if state.percentage is not None else -1.0,
            "deadline": state.deadline if state.deadline is not None else -1.0,
            "can_act": state.can_act,
            "visible": state.visible(now),
            "message": self.notice or self.availability.reason,
            "telemetry": self.fresh(self.report),
        }
