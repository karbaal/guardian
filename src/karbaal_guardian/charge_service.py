# SPDX-License-Identifier: GPL-3.0-or-later
"""Fedora's privileged charging mechanism. This process has no desktop or power actions."""

import json
import logging
import os
import re
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from stat import S_IWUSR
from time import CLOCK_BOOTTIME, clock_gettime

from .core import Capability
from .hardware import Sysfs
from .preferences import write_json
from .protection import ReturnCondition

LOG = logging.getLogger(__name__)
END = "charge_control_end_threshold"
START = "charge_control_start_threshold"
BEHAVIOUR = "charge_behaviour"
ATTRIBUTES = frozenset((END, START, BEHAVIOUR, "type", "scope", "present"))
MAX_OVERRIDE_SECONDS = 3 * 60 * 60
RESTORE_RETRY_SECONDS = 60


class ChargeError(Exception):
    """An expected refusal or a failed hardware operation."""


class ChargeUnavailable(ChargeError):
    """An operation blocked by a temporarily uninspectable interface."""


@dataclass(frozen=True)
class Device:
    directory: int
    path: str
    inode: int
    mount: int

    def attribute(self, name: str, flags: int = os.O_RDONLY) -> int:
        if name not in ATTRIBUTES:
            raise ChargeError("Unknown charging attribute")
        return os.open(name, flags | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=self.directory)

    def read(self, name: str) -> str | None:
        try:
            with os.fdopen(self.attribute(name), encoding="ascii") as stream:
                return stream.read(1024).strip()
        except FileNotFoundError:
            return None

    def writable(self, name: str) -> bool:
        try:
            fd = self.attribute(name)
        except FileNotFoundError:
            return False
        with os.fdopen(fd, "rb") as stream:
            return bool(os.fstat(stream.fileno()).st_mode & S_IWUSR)

    def write(self, name: str, expected: str) -> None:
        if name not in (END, BEHAVIOUR):
            raise ChargeError("Attribute is read-only in Guardian")
        fd = self.attribute(name, os.O_WRONLY | os.O_TRUNC)
        with os.fdopen(fd, "w", encoding="ascii") as out:
            out.write(expected + "\n")
        observed = self.read(name)
        value = parse_behaviour(observed)[0] if name == BEHAVIOUR else observed
        if value != expected:
            raise ChargeError(f"Requested {expected}, driver reported {value or 'unavailable'}")


def parse_behaviour(raw: str | None) -> tuple[str | None, frozenset[str]]:
    if raw is None:
        return None, frozenset()
    values = raw.split()
    selected = [option[1:-1] for option in values if re.fullmatch(r"\[[a-z-]+\]", option)]
    if len(selected) != 1 or any(not re.fullmatch(r"(?:[a-z-]+|\[[a-z-]+\])", v) for v in values):
        return None, frozenset()
    return selected[0], frozenset(option.strip("[]") for option in values)


def read_percent(raw: str | None) -> int | None:
    if raw is None or re.fullmatch(r"[0-9]{1,3}", raw) is None:
        return None
    value = int(raw)
    return value if value <= 100 else None


@dataclass
class Lease:
    uid: int
    boot: str
    path: str
    inode: int
    mount: int
    attribute: str
    before: str
    requested: str
    condition: str
    deadline: float
    recovery: bool = False
    restore_due: float | None = None

    def validate(self) -> None:
        if (
            any(type(value) is not int or value < 0 for value in (self.uid, self.inode, self.mount))
            or not isinstance(self.boot, str)
            or not self.boot
            or not isinstance(self.path, str)
            or not Path(self.path).is_absolute()
            or type(self.recovery) is not bool
            or self.condition not in tuple(ReturnCondition)
        ):
            raise ValueError("Invalid override identity")
        for value in (
            (self.deadline,) if self.restore_due is None else (self.deadline, self.restore_due)
        ):
            if type(value) not in (int, float) or not 0 <= value <= 2**53:
                raise ValueError("Invalid override timestamp")
        if self.attribute == END:
            if (
                not isinstance(self.before, str)
                or not read_percent(self.before)
                or not 1 <= int(self.before) < 100
                or self.requested != "100"
            ):
                raise ValueError("Invalid end-threshold override")
        elif self.attribute != BEHAVIOUR or (self.before, self.requested, self.condition) != (
            "auto",
            "inhibit-charge",
            "unplug",
        ):
            raise ValueError("Invalid charging behaviour override")


class ChargeMechanism:
    def __init__(
        self,
        state: Path,
        conflicts,
        *,
        root: Path = Path("/sys/class/power_supply"),
        devices: Path = Path("/sys/devices"),
        boot: str | None = None,
        now=None,
    ) -> None:
        self.state = state
        self.root = root
        self.devices = devices
        self.boot = boot or Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        self.conflicts = conflicts
        self.now = now or (lambda: clock_gettime(CLOCK_BOOTTIME))
        self.sysfs = Sysfs(root)
        self.lease: Lease | None = None
        self.error = ""
        self.invalid_state = False
        try:
            self.lease = Lease(**json.loads(state.read_text(encoding="utf-8")))
            self.lease.validate()
            if (
                self.lease.boot != self.boot
                or self.lease.deadline > self.now() + MAX_OVERRIDE_SECONDS
            ):
                self.lease.recovery = True
        except FileNotFoundError:
            pass
        except (OSError, ValueError, TypeError):
            self.invalid_state = True
            self.lease = None
            self.error = "Unable to read the charging recovery record"
            LOG.exception("charging_recovery_record_invalid")

    @contextmanager
    def device(self):
        supply = self.sysfs.read()
        if supply.issue or not supply.batteries:
            raise ChargeUnavailable("Internal battery telemetry is unavailable")
        if len(supply.batteries) != 1:
            raise ChargeError("Exactly one accessible internal battery is required")
        name = supply.batteries[0].name
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name) is None:
            raise ChargeError("Invalid battery identity")
        path = (self.root / name).resolve(strict=True)
        if not path.is_relative_to(self.devices) or path.parent.name != "power_supply":
            raise ChargeError("Battery resolved outside the power-supply device tree")
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            identity = os.fstat(fd)
            device = Device(fd, str(path), identity.st_ino, identity.st_dev)
            if device.read("type") != "Battery" or device.read("scope") == "Device":
                raise ChargeError("Target is not an internal battery")
            if device.read("present") not in (None, "1"):
                raise ChargeError("Battery is absent")
            yield device, supply
        finally:
            os.close(fd)

    def status(self, uid: int) -> dict[str, int | str | bool]:
        lease = self.lease
        result: dict[str, int | str | bool] = {
            "limit": Capability.UNAVAILABLE.value,
            "pause": Capability.UNAVAILABLE.value,
            "end": -1,
            "mode": "",
            "override": "",
            "can_restore": lease is not None and lease.uid == uid,
            "ac": False,
            "range": "Percentage setting. Effective driver range and step are unknown.",
            "message": self.error,
        }
        try:
            with self.device() as (device, supply):
                raw = device.read(END)
                end = read_percent(raw)
                mode, modes = parse_behaviour(device.read(BEHAVIOUR))
                result["end"] = end if end is not None else -1
                result["mode"] = mode or ""
                result["ac"] = supply.external_power is True
                result["limit"] = self._capability(device, END, end is not None)
                result["pause"] = self._capability(device, BEHAVIOUR, mode is not None)
                if mode is not None and not {"auto", "inhibit-charge"} <= modes:
                    result["pause"] = Capability.UNSUPPORTED.value
                try:
                    if conflict := self.conflicts(supply.batteries[0].name):
                        result["limit"] = result["pause"] = Capability.CONFLICTING.value
                        result["message"] = conflict
                except ChargeUnavailable as exc:
                    result["limit"] = result["pause"] = Capability.UNAVAILABLE.value
                    result["message"] = str(exc)
                if self.invalid_state:
                    result["limit"] = result["pause"] = Capability.UNAVAILABLE.value
                if lease:
                    observed = self._observe(device, lease.attribute)
                    if (
                        not self._same_device(device, lease)
                        or lease.recovery
                        or observed != lease.requested
                    ):
                        result["override"] = "recovery"
                        if not result["message"]:
                            result["message"] = "Charging override requires reconciliation"
                    elif lease.restore_due is not None:
                        result["override"] = "restoring"
                        if not result["message"]:
                            result["message"] = "Waiting to restore the previous charging state"
                    else:
                        result["override"] = "full" if lease.attribute == END else "paused"
        except (ChargeError, OSError, UnicodeError) as exc:
            result["message"] = str(exc)
        return result

    @staticmethod
    def _capability(device: Device, attr: str, valid: bool) -> str:
        if not device.writable(attr):
            return Capability.UNSUPPORTED.value
        return (Capability.SUPPORTED if valid else Capability.UNKNOWN).value

    def _same_device(self, device: Device, lease: Lease) -> bool:
        return (
            device.path == lease.path
            and self.boot == lease.boot
            and (device.inode, device.mount) == (lease.inode, lease.mount)
        )

    def _permit(self, device: Device) -> None:
        if self.invalid_state:
            raise ChargeError(self.error)
        if conflict := self.conflicts(Path(device.path).name):
            raise ChargeError(conflict)

    def _validate_limit(self, device: Device, value: int) -> None:
        if type(value) is not int or not 1 <= value <= 100:
            raise ChargeError("Charge limit must be a whole percentage from 1 to 100")
        if not device.writable(END) or read_percent(device.read(END)) is None:
            raise ChargeError("No verifiable end-threshold control")
        raw_start = device.read(START)
        if raw_start is not None:
            start = read_percent(raw_start)
            if start is None or start >= value:
                raise ChargeError("End threshold must exceed the existing start threshold")

    def _save(self, lease: Lease) -> None:
        write_json(self.state, asdict(lease), durable=True)
        self.lease = lease

    def _clear(self) -> None:
        self.state.unlink(missing_ok=True)
        self.lease = None
        self.error = ""

    def apply(self, uid: int, maximum: int) -> None:
        with self.device() as (device, _):
            self._permit(device)
            self._validate_limit(device, maximum)
            if self.lease is not None:
                if self.lease.uid != uid or not self.lease.recovery:
                    raise ChargeError("Restore the active override before applying a profile")
                if self.lease.attribute != END:
                    raise ChargeError("Restore the charging behaviour before applying a profile")
            if device.read(END) != str(maximum):
                device.write(END, str(maximum))
            if self.lease:
                self._clear()
            self.error = ""

    def start(self, uid: int, mode: str, maximum: int, condition: str, seconds: int) -> None:
        if self.lease:
            raise ChargeError("Restore the previous charging override first")
        if condition not in tuple(ReturnCondition) or not 1 <= seconds <= MAX_OVERRIDE_SECONDS:
            raise ChargeError("Invalid override deadline")
        with self.device() as (device, supply):
            self._permit(device)
            if supply.external_power is not True:
                raise ChargeError("Connect external power before starting an override")
            if mode == "full":
                self._validate_limit(device, maximum)
                self._validate_limit(device, 100)
                if device.read(END) != str(maximum) or maximum == 100:
                    raise ChargeError("Apply and verify the profile limit before starting")
                behaviour, _ = parse_behaviour(device.read(BEHAVIOUR))
                if behaviour not in (None, "auto"):
                    raise ChargeError("Charging is managed by another behaviour")
                if condition == ReturnCondition.FULL:
                    percentage = supply.batteries[0].measurements.get("percentage")
                    if percentage is None or percentage == 100:
                        raise ChargeError("A battery reading below 100% is required")
                attribute, before, requested = END, str(maximum), "100"
            elif mode == "paused":
                selected, choices = parse_behaviour(device.read(BEHAVIOUR))
                if (
                    selected != "auto"
                    or not {"auto", "inhibit-charge"} <= choices
                    or not device.writable(BEHAVIOUR)
                ):
                    raise ChargeError("Pause and Resume require driver inhibit and auto support")
                condition = ReturnCondition.UNPLUG
                attribute, before, requested = BEHAVIOUR, selected, "inhibit-charge"
            else:
                raise ChargeError("Unknown charging mode")
            lease = Lease(
                uid,
                self.boot,
                device.path,
                device.inode,
                device.mount,
                attribute,
                before,
                requested,
                condition,
                self.now() + seconds,
            )
            self._save(lease)
            try:
                device.write(attribute, requested)
            except (ChargeError, OSError, UnicodeError):
                self._save(Lease(**{**asdict(lease), "recovery": True}))
                raise
            self.error = ""

    @staticmethod
    def _observe(device: Device, attribute: str) -> str | None:
        raw = device.read(attribute)
        return raw if attribute == END else parse_behaviour(raw)[0]

    def restore(self, uid: int, *, automatic: bool = False) -> None:
        if (lease := self.lease) is None or lease.uid != uid:
            raise ChargeError("No charging override owned by this user")
        with self.device() as (device, _):
            self._permit(device)
            if device.path != lease.path:
                raise ChargeError("Original battery is unavailable")
            if (automatic or lease.boot == self.boot) and not self._same_device(device, lease):
                raise ChargeError("Battery identity changed during the override")
            observed = self._observe(device, lease.attribute)
            if observed != lease.before:
                if observed != lease.requested:
                    raise ChargeError("Observed charging state changed outside Guardian")
                if lease.attribute == END:
                    self._validate_limit(device, int(lease.before))
                else:
                    _, choices = parse_behaviour(device.read(BEHAVIOUR))
                    if lease.before != "auto" or "auto" not in choices:
                        raise ChargeError("Automatic charging mode is unavailable")
                device.write(lease.attribute, lease.before)
            self._clear()

    def _record_recovery(self, lease: Lease, exc: Exception) -> None:
        lease.recovery = True
        self.error = str(exc)
        try:
            self._save(lease)
        except OSError:
            LOG.exception("charging_recovery_record_write_failed")
        LOG.warning("charging_override_requires_recovery", extra={"reason": self.error})

    def tick(self) -> None:
        if (lease := self.lease) is None or lease.recovery:
            return
        try:
            with self.device() as (device, supply):
                if not self._same_device(device, lease):
                    raise ChargeError("Battery identity changed during the override")
                full = supply.batteries[0].measurements.get("percentage") == 100
                end = (
                    supply.external_power is False
                    or self.now() >= lease.deadline
                    or (lease.condition == ReturnCondition.FULL and full)
                )
                if end and lease.restore_due is None:
                    lease.restore_due = self.now()
                    self._save(lease)
                observed = self._observe(device, lease.attribute)
                if lease.restore_due is None and observed != lease.requested:
                    raise ChargeError("Charging state changed during the override")
            if lease.restore_due is not None:
                self.restore(lease.uid, automatic=True)
        except (ChargeUnavailable, FileNotFoundError) as exc:
            due = lease.restore_due if lease.restore_due is not None else lease.deadline
            if self.now() >= due + RESTORE_RETRY_SECONDS:
                self._record_recovery(lease, exc)
        except (ChargeError, OSError, UnicodeError) as exc:
            self._record_recovery(lease, exc)
