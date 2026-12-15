# SPDX-License-Identifier: GPL-3.0-or-later
import os

import pytest

from karbaal_guardian.charge_service import BEHAVIOUR, END, ChargeError, ChargeMechanism, Device


@pytest.fixture
def battery(tmp_path):
    root = tmp_path / "class" / "power_supply"
    devices = tmp_path / "devices"
    supply = devices / "test" / "power_supply"
    bat = supply / "BAT0"
    ac = supply / "AC"
    root.mkdir(parents=True)
    bat.mkdir(parents=True)
    ac.mkdir()
    (root / "BAT0").symlink_to(bat)
    (root / "AC").symlink_to(ac)
    for name, value in {"type": "Battery", "present": "1", "capacity": "60", END: "80"}.items():
        (bat / name).write_text(value)
    (ac / "type").write_text("Mains")
    (ac / "online").write_text("1")
    state = tmp_path / "state" / "override.json"
    clock = [0]
    conflict = [""]

    def factory(boot="a"):
        return ChargeMechanism(
            state,
            lambda _name: conflict[0],
            root=root,
            devices=devices,
            boot=boot,
            now=lambda: clock[0],
        )

    return factory, bat, ac, conflict, clock, root


def test_end_only_profiles_and_conflicting_manager(battery):
    factory, bat, _ac, conflict, _clock, root = battery
    mechanism = factory()
    assert mechanism.status(1000)["pause"] == "Unsupported"
    assert mechanism.status(1000)["limit"] == "Supported"
    mechanism.apply(1000, 60)
    assert mechanism.status(1000)["end"] == 60
    assert (bat / END).read_text().strip() == "60"
    for invalid in (False, 0, 101):
        with pytest.raises(ChargeError, match="whole percentage"):
            mechanism.apply(1000, invalid)
    conflict[0] = "UPower is actively managing charging thresholds"
    assert mechanism.status(1000)["limit"] == "Conflicting"
    with pytest.raises(ChargeError, match="UPower"):
        mechanism.apply(1000, 55)
    conflict[0] = ""
    (root / "BAT1").symlink_to(bat)
    with pytest.raises(ChargeError, match="Exactly one"):
        mechanism.apply(1000, 55)


def test_failed_writes_readback_and_symlink_refusal(battery, monkeypatch):
    factory, bat, *_ = battery
    mechanism = factory()
    original = Device.read

    def rounded(device, name):
        value = original(device, name)
        return "75" if name == END and value == "73" else value

    monkeypatch.setattr(Device, "read", rounded)
    with pytest.raises(ChargeError, match="driver reported 75"):
        mechanism.apply(1000, 73)

    (bat / END).chmod(0o444)
    with pytest.raises(ChargeError, match="No verifiable"):
        mechanism.apply(1000, 80)
    (bat / END).unlink()
    guard = bat / "untouched"
    guard.write_text("80")
    (bat / END).symlink_to(guard)
    with pytest.raises(OSError):
        mechanism.apply(1000, 60)
    assert guard.read_text() == "80"


def test_full_override_restart_timeout_unplug_and_profile_restoration(battery):
    factory, bat, ac, _conflict, clock, _root = battery
    mechanism = factory()
    with pytest.raises(ChargeError, match="Apply and verify"):
        mechanism.start(1000, "full", 60, "timer", 60)
    mechanism.apply(1000, 60)
    mechanism.start(1000, "full", 60, "timer", 60)
    assert mechanism.status(1000)["override"] == "full"
    with pytest.raises(ChargeError, match="owned"):
        mechanism.restore(1001)
    with pytest.raises(ChargeError, match="Restore"):
        mechanism.apply(1000, 70)
    restarted = factory()
    clock[0] = 60
    restarted.tick()
    assert restarted.lease is None
    assert (bat / END).read_text().strip() == "60"
    restarted.start(1000, "full", 60, "full", 60)
    (bat / "capacity").write_text("100")
    restarted.tick()
    assert (bat / END).read_text().strip() == "60"
    restarted.start(1000, "full", 60, "unplug", 60)
    (ac / "online").write_text("0")
    restarted.tick()
    assert (bat / END).read_text().strip() == "60"
    with pytest.raises(ChargeError, match="external power"):
        restarted.start(1000, "full", 60, "unplug", 60)


def test_reboot_drift_and_explicit_recovery(battery):
    factory, bat, *_ = battery
    mechanism = factory()
    mechanism.start(1000, "full", 80, "unplug", 60)
    rebooted = factory("b")
    rebooted.tick()
    assert rebooted.status(1000)["override"] == "recovery"
    assert (bat / END).read_text().strip() == "100"
    (bat / END).write_text("75")
    with pytest.raises(ChargeError, match="outside Guardian"):
        rebooted.restore(1000)
    assert (bat / END).read_text() == "75"
    rebooted.apply(1000, 80)
    assert (bat / END).read_text().strip() == "80"
    assert rebooted.lease is None


def test_end_threshold_alone_never_enables_native_pause(battery, monkeypatch):
    factory, bat, *_ = battery
    (bat / "capacity").write_text("65")
    (bat / "status").write_text("Charging")
    mechanism = factory()
    monkeypatch.setattr(Device, "write", lambda *_: pytest.fail("unexpected threshold write"))
    assert mechanism.status(1000)["pause"] == "Unsupported"
    with pytest.raises(ChargeError, match="inhibit and auto"):
        mechanism.start(1000, "paused", 80, "unplug", 60)
    assert mechanism.lease is None
    assert (bat / END).read_text() == "80"


def test_pause_is_independent_and_no_forced_discharge(battery, monkeypatch):
    factory, bat, *_ = battery
    (bat / END).unlink()
    (bat / BEHAVIOUR).write_text("[auto] inhibit-charge force-discharge")
    real_write = Device.write

    def behaviour_write(device, name, value):
        if name != BEHAVIOUR:
            real_write(device, name, value)
            return
        assert value in ("auto", "inhibit-charge")
        options = ("auto", "inhibit-charge", "force-discharge")
        with os.fdopen(device.attribute(name, os.O_WRONLY | os.O_TRUNC), "w") as stream:
            stream.write(
                " ".join(f"[{option}]" if option == value else option for option in options)
            )

    monkeypatch.setattr(Device, "write", behaviour_write)
    mechanism = factory()
    assert mechanism.status(1000)["pause"] == "Supported"
    assert mechanism.status(1000)["limit"] == "Unsupported"
    mechanism.start(1000, "paused", 80, "unplug", 60)
    assert mechanism.status(1000)["mode"] == "inhibit-charge"
    mechanism.restore(1000)
    assert mechanism.status(1000)["mode"] == "auto"


def test_denied_polkit_request_does_not_change_charge_controls(battery, monkeypatch):
    pytest.importorskip("gi")
    from karbaal_guardian.charge_bus import ChargeBus, ChargeBusError

    factory, bat, *_ = battery

    class Reply:
        error = ""

        def return_dbus_error(self, name, _message):
            self.error = name

    class Connection:
        def __init__(self, authorized):
            self.authorized = authorized

        def call_finish(self, _result):
            return self

        def unpack(self):
            return ((self.authorized, False, {}),)

    exported = ChargeBus.__new__(ChargeBus)
    exported.mechanism = factory()
    monkeypatch.setattr(exported, "_denied_session", lambda *_: "")
    reply = Reply()
    operation = (":1.3", 1000, "Apply", (60,), reply)
    exported.authorized(Connection(False), None, operation)
    assert reply.error == ChargeBusError.DENIED.dbus_name
    assert (bat / END).read_text().strip() == "80"


def test_unplug_intent_survives_temporary_upower_outage_and_restart(battery):
    from karbaal_guardian.charge_service import ChargeUnavailable

    factory, bat, ac, _, clock, _ = battery
    mechanism = factory()
    mechanism.start(1000, "full", 80, "unplug", 120)
    (ac / "online").write_text("0")

    def unavailable(_name):
        raise ChargeUnavailable("UPower is restarting")

    mechanism.conflicts = unavailable
    clock[0] = 5
    mechanism.tick()
    assert mechanism.lease is not None
    assert (bat / END).read_text().strip() == "100"
    assert mechanism.status(1000)["end"] == 100
    assert mechanism.status(1000)["override"] == "restoring"

    (ac / "online").write_text("1")
    restarted = factory()
    restarted.tick()
    assert restarted.lease is None
    assert (bat / END).read_text().strip() == "80"


def test_invalid_recovery_record_blocks_writes_without_crashing(battery):
    import json
    from dataclasses import asdict

    factory, bat, *_ = battery
    mechanism = factory()
    mechanism.start(1000, "full", 80, "unplug", 120)
    assert mechanism.lease is not None
    stored = asdict(mechanism.lease)
    stored["deadline"] = "next week"
    mechanism.state.write_text(json.dumps(stored))
    restarted = factory()
    assert restarted.status(1000)["limit"] == "Unavailable"
    restarted.tick()
    with pytest.raises(ChargeError, match="recovery record"):
        restarted.apply(1000, 60)
    assert (bat / END).read_text().strip() == "100"
