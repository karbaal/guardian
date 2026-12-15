# SPDX-License-Identifier: GPL-3.0-or-later
"""Profile settings and transient charging policy without platform dependencies."""

from dataclasses import dataclass, replace
from enum import StrEnum


class AcknowledgmentMode(StrEnum):
    STANDARD = "standard"
    PERSISTENT = "persistent"
    STRICT = "strict"


class PowerAction(StrEnum):
    NOTIFY = "notification"
    HIBERNATE = "hibernate"
    SUSPEND = "suspend"
    SHUTDOWN = "shutdown"


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    description: str
    icon: str
    maximum: int
    warning: int
    notifications: bool = True
    action: PowerAction = PowerAction.NOTIFY
    timeout: int = 30
    automatic_fallback: bool = False
    acknowledgment: AcknowledgmentMode = AcknowledgmentMode.PERSISTENT


BUILT_INS = (
    Profile("desk", "Desk Mode", "Mostly plugged in", "video-display-symbolic", 60, 20),
    Profile("balanced", "Balanced Mode", "Everyday use", "guardian-laptop-symbolic", 80, 20),
    Profile(
        "travel", "Travel Mode", "More time unplugged", "guardian-travel-bag-symbolic", 100, 15
    ),
    Profile(
        "custom", "Custom Mode", "Set your own thresholds", "preferences-system-symbolic", 60, 20
    ),
)
BUILT_INS_BY_ID = {profile.id: profile for profile in BUILT_INS}
PROFILE_ICONS = tuple(profile.icon for profile in BUILT_INS) + (
    "battery-good-symbolic",
    "weather-clear-symbolic",
    "security-high-symbolic",
)


@dataclass(frozen=True)
class ProfileLibrary:
    profiles: tuple[Profile, ...] = BUILT_INS
    active_id: str = "desk"

    @property
    def active(self) -> Profile:
        return next(profile for profile in self.profiles if profile.id == self.active_id)

    def save(self, profile: Profile) -> "ProfileLibrary":
        if any(existing.id == profile.id for existing in self.profiles):
            profiles = tuple(
                profile if existing.id == profile.id else existing for existing in self.profiles
            )
        else:
            profiles = (*self.profiles, profile)
        return ProfileLibrary(profiles, profile.id)

    def delete(self, profile_id: str) -> "ProfileLibrary":
        profiles = tuple(profile for profile in self.profiles if profile.id != profile_id)
        if not profiles:
            return self
        active_id = profiles[0].id if profile_id == self.active_id else self.active_id
        return ProfileLibrary(profiles, active_id)

    def restore_defaults(self) -> "ProfileLibrary":
        custom = tuple(profile for profile in self.profiles if profile.id not in BUILT_INS_BY_ID)
        return replace(self, profiles=BUILT_INS + custom)


class ChargingMode(StrEnum):
    PROFILE = "profile"
    PAUSED = "paused"
    FULL = "full"


class ReturnCondition(StrEnum):
    FULL = "full"
    TIMER = "timer"
    UNPLUG = "unplug"


@dataclass(frozen=True)
class ChargingOverride:
    mode: ChargingMode
    until: ReturnCondition = ReturnCondition.UNPLUG
    deadline: float | None = None

    def expired(self, *, ac: bool | None, percentage: float | None, now: float) -> bool:
        return (
            ac is False
            or (self.until is ReturnCondition.FULL and percentage == 100)
            or (self.deadline is not None and now >= self.deadline)
        )


@dataclass(frozen=True)
class ChargingState:
    mode: ChargingMode
    maximum: int

    @classmethod
    def effective(cls, profile: Profile, override: ChargingOverride | None) -> "ChargingState":
        mode = override.mode if override else ChargingMode.PROFILE
        return cls(mode, 100 if mode is ChargingMode.FULL else profile.maximum)
