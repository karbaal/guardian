# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path

import pytest

from karbaal_guardian.cli import main
from karbaal_guardian.core import (
    Battery,
    Capability,
    Source,
    Thresholds,
    capability,
    measurements,
    threshold_conflict,
)
from karbaal_guardian.hardware import Sysfs, Udev, UPower, udev_thresholds
from karbaal_guardian.services import Monitor


class MockUPower:
    def devices(self):
        return [
            {"Type": 1, "Online": True},
            {
                "Type": 2,
                "NativePath": "BAT0",
                "PowerSupply": True,
                "IsPresent": True,
                "Percentage": 58,
                "State": 2,
                "ChargeCycles": -1,
                "ChargeStartThreshold": 75,
                "ChargeEndThreshold": 80,
                "ChargeThresholdSettingsSupported": 2,
                "ChargeThresholdEnabled": False,
                "Serial": "private",
            },
            {"Type": 2, "NativePath": "mouse", "PowerSupply": False, "IsPresent": True},
        ]


class FixturePlatform:
    def __init__(self, root: Path) -> None:
        self.root = root

    def adapters(self):
        return UPower(MockUPower()), Sysfs(self.root), Udev(lambda path: "75,80", self.root)


@pytest.mark.parametrize("end", [60, 100])
def test_asus_and_cli(tmp_path, capsys, end):
    battery = tmp_path / "BAT0"
    battery.mkdir()
    attributes = {
        "type": "Battery",
        "capacity": "59",
        "cycle_count": "7",
        "charge_control_end_threshold": str(end),
        "energy_full": "51000000",
        "energy_full_design": "50000000",
    }
    for key, value in attributes.items():
        (battery / key).write_text(value)
    monitor = Monitor(FixturePlatform(tmp_path))
    report = monitor.snapshot()
    assert report.external_power is True
    assert set(report.batteries) == {"BAT0"}
    readings = report.batteries["BAT0"]
    assert capability(readings, "end", report.issues) == Capability.SUPPORTED
    assert capability(readings, "start", report.issues) == Capability.UNSUPPORTED
    assert threshold_conflict(readings)
    values = measurements(readings)
    assert values["percentage"] == (58, Source.UPOWER)
    assert values["cycles"] == (7, Source.SYSFS)
    assert values["health"] == (102, Source.CALCULATED)
    for args, expected in (
        (["status"], "Discharging"),
        (["battery", "info"], "Estimated health: 102%"),
        (["charge", "status"], f"End: {end}%"),
        (["diagnose"], "Conflicting values"),
    ):
        assert main(args, monitor=monitor) == 0
        output = capsys.readouterr().out
        assert expected in output
        assert "private" not in output
    assert (battery / "charge_control_end_threshold").read_text() == str(end)


def test_unknown_unavailable_and_conflicting_support():
    assert capability({}, "start", {}) == Capability.UNKNOWN
    assert capability({}, "end", {Source.SYSFS: "unavailable"}) == Capability.UNAVAILABLE
    sources = {
        Source.SYSFS: Battery("BAT0", thresholds=Thresholds(end_support=True)),
        Source.UPOWER: Battery("BAT0", thresholds=Thresholds(end_support=False)),
    }
    assert capability(sources, "end", {}) == Capability.CONFLICTING


@pytest.mark.parametrize("value", ["5,101", "three,80", "80", "80,80,80"])
def test_malformed_udev(value):
    assert udev_thresholds(value) is None


def test_partial_udev():
    assert udev_thresholds("_,80") == Thresholds(end=80)


def test_upower_unavailable():
    class Unavailable:
        def devices(self):
            raise OSError

    assert UPower(Unavailable()).read().issue == "Service unavailable"


def test_sysfs_fallback_uses_measured_units(tmp_path):
    battery = tmp_path / "BAT0"
    battery.mkdir()
    for name, value in {
        "type": "Battery",
        "scope": "System",
        "status": "Charging",
        "capacity": "invalid",
        "power_now": "-3000000",
        "charge_full": "4200000",
        "charge_full_design": "5000000",
    }.items():
        (battery / name).write_text(value)
    ac = tmp_path / "AC"
    ac.mkdir()
    (ac / "type").write_text("Mains")
    (ac / "online").write_text("0")
    result = Sysfs(tmp_path).read()
    assert result.external_power is False
    values = measurements({Source.SYSFS: result.batteries[0]})
    assert "percentage" not in values
    assert values["power_W"] == (3, Source.SYSFS)
    assert values["full_Ah"] == (4.2, Source.SYSFS)
    assert values["health"] == (84, Source.CALCULATED)
    assert values["state"] == ("Charging", Source.SYSFS)


def test_upower_normalizes_signed_rate_and_omits_sentinels():
    class Charging:
        def devices(self):
            return [
                {
                    "Type": 2,
                    "NativePath": "BAT0",
                    "PowerSupply": True,
                    "IsPresent": True,
                    "State": 1,
                    "EnergyRate": -12.8,
                    "ChargeCycles": -1,
                    "ChargeEndThreshold": 2**32 - 1,
                },
                {
                    "Type": 2,
                    "NativePath": "invalid\nname",
                    "PowerSupply": True,
                    "IsPresent": True,
                },
            ]

    (battery,) = UPower(Charging()).read().batteries
    assert battery.measurements == {"state": "Charging", "power_W": 12.8}
    assert battery.thresholds.end is None
