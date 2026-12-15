# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from karbaal_guardian.background_policy import ActionAvailability, BackgroundProtection
from karbaal_guardian.core import Battery, Report, Source
from karbaal_guardian.protection import BUILT_INS, AcknowledgmentMode, PowerAction

PROFILE = replace(
    BUILT_INS[0], warning=20, timeout=60, action=PowerAction.HIBERNATE, automatic_fallback=True
)
READY = ActionAvailability(True)


def snapshot(percentage=20, *, ac=False, conflict=False):
    return Report(
        datetime.now(UTC),
        {
            "BAT0": {
                Source.SYSFS: Battery("BAT0", {"percentage": percentage, "state": "Discharging"})
            }
        },
        ac,
        Source.SYSFS,
        {},
        external_conflicting=conflict,
    )


def execute(engine, episode, now, actions, *, automatic=True, report=None, **options):
    engine.execute(
        episode,
        now,
        automatic=automatic,
        current_profile=options.pop("current_profile", lambda: engine.profile),
        snapshot=options.pop("snapshot", lambda: report or snapshot()),
        available=options.pop("available", lambda _: READY),
        claim=options.pop("claim", lambda: True),
        dispatch=actions.append,
        **options,
    )


@pytest.mark.parametrize("mode", list(AcknowledgmentMode))
def test_unattended_20_percent_60_seconds_without_desktop(mode):
    profile = replace(PROFILE, acknowledgment=mode)
    service = BackgroundProtection()
    service.update(snapshot(), profile, READY, 0)
    episode = service.episode
    assert service.view(0)["deadline"] == 60
    actions = []
    service.update(snapshot(19), profile, READY, 30)
    assert service.episode == episode
    with pytest.raises(ValueError, match="no longer pending"):
        execute(service, episode, 59, actions)
    execute(service, episode, 60, actions)
    with pytest.raises(ValueError, match="no longer pending"):
        execute(service, episode, 61, actions)
    assert actions == [PowerAction.HIBERNATE]


@pytest.mark.parametrize("action", list(PowerAction))
def test_default_does_not_dispatch_and_manual_actions_are_exact(action):
    service = BackgroundProtection()
    service.update(snapshot(), replace(PROFILE, action=action, automatic_fallback=False), READY, 0)
    assert service.view(0)["deadline"] == -1
    actions = []
    episode = service.episode
    with pytest.raises(ValueError, match="no longer pending"):
        execute(service, episode, 100, actions)
    if action is PowerAction.NOTIFY:
        with pytest.raises(ValueError, match="no longer pending"):
            execute(service, episode, 100, actions, automatic=False)
        assert not actions
    else:
        execute(service, episode, 100, actions, automatic=False)
        assert actions == [action]


@pytest.mark.parametrize(
    "report",
    [snapshot(ac=True), snapshot(ac=None), snapshot(conflict=True), snapshot(21), snapshot(None)],
)
def test_dispatch_rechecks_latest_power_and_charge(report):
    service = BackgroundProtection()
    service.update(snapshot(), PROFILE, READY, 0)
    actions = []
    with pytest.raises(ValueError, match="status changed"):
        execute(service, service.episode, 60, actions, report=report)
    assert actions == []


def test_strict_cancel_snooze_and_suspend_restart_the_countdown_safely():
    service = BackgroundProtection()
    profile = replace(PROFILE, acknowledgment=AcknowledgmentMode.STRICT)
    service.update(snapshot(), profile, READY, 0)
    episode = service.episode
    with pytest.raises(ValueError, match="confirmation"):
        service.respond(episode, "snooze", "", 4)
    service.respond(episode, "snooze", "CONTINUE", 4)
    service.update(snapshot(), profile, READY, 303)
    assert not service.view(303)["visible"]
    service.update(snapshot(), profile, READY, 304)
    assert service.view(304)["deadline"] == 364
    service.interrupt()
    assert service.view(305)["deadline"] == -1
    service.update(snapshot(), profile, READY, 400)
    assert service.view(400)["deadline"] == 460
    service.respond(episode, "cancel", "", 401)
    service.update(snapshot(), profile, READY, 500)
    assert service.view(500)["deadline"] == -1
    service.update(snapshot(ac=True), profile, READY, 510)
    assert not service.episode
    with pytest.raises(ValueError, match="expired"):
        service.respond(episode, "acknowledge", "CONTINUE", 511)


def test_service_recovery_claim_denial_and_profile_change():
    service = BackgroundProtection()
    service.update(snapshot(), PROFILE, READY, 0)
    calls = []
    with pytest.raises(ValueError, match="Blocked"):
        execute(
            service,
            service.episode,
            60,
            calls,
            available=lambda _: ActionAvailability(False, "Blocked"),
        )
    service.update(snapshot(), PROFILE, READY, 61)
    choices = iter((PROFILE, replace(PROFILE, automatic_fallback=False)))
    with pytest.raises(ValueError, match="profile changed"):
        execute(service, service.episode, 121, calls, current_profile=lambda: next(choices))
    stale = replace(snapshot(), observed_at=datetime.now(UTC) - timedelta(minutes=2))
    service.update(stale, PROFILE, READY, 122)
    assert service.view(122)["deadline"] == -1
    service.update(snapshot(), PROFILE, READY, 123)
    with pytest.raises(ValueError, match="claimed"):
        execute(service, service.episode, 183, calls, claim=lambda: False)
    assert service.dispatched
    assert not calls


def test_logind_respects_blockers_and_requests_keyed_noninteractive_action():
    pytest.importorskip("gi")
    from karbaal_guardian.power import Logind

    class Bus:
        blockers = [("sleep", "", "", "block-weak", 0, 0)]
        result = "yes"
        calls = []

        def is_closed(self):
            return False

        def call_sync(self, _destination, _path, _interface, method, params, *_args):
            self.calls.append((method, params))
            return self

        def unpack(self):
            method = self.calls[-1][0]
            if method == "ListInhibitors":
                return (self.blockers,)
            return (self.result,) if method.startswith("Can") else ()

    bus = Bus()
    adapter = Logind(bus)
    assert adapter.available(PowerAction.SUSPEND) == (False, "Blocked by a system inhibitor")
    assert adapter.available(PowerAction.SHUTDOWN) == (True, "")
    bus.blockers = [("sleep", "", "", "delay", 0, 0)]
    assert adapter.available(PowerAction.HIBERNATE) == (True, "")
    adapter.dispatch(PowerAction.HIBERNATE)
    method, arguments = bus.calls[-1]
    assert method == "HibernateWithFlags"
    assert arguments.unpack() == (1,)
    bus.result = "challenge"
    assert adapter.available(PowerAction.HIBERNATE) == (False, "System authentication required")


def test_expired_telemetry_rearms_only_after_full_countdown():
    service = BackgroundProtection()
    service.update(snapshot(), PROFILE, READY, 0)
    episode = service.episode
    assert service.report is not None
    service.report = replace(service.report, observed_at=datetime.now(UTC) - timedelta(seconds=21))
    with pytest.raises(ValueError, match="no longer pending"):
        execute(service, episode, 60, [])
    assert service.view(60)["deadline"] == -1
    assert not service.view(60)["can_act"]
    service.update(snapshot(), PROFILE, READY, 61)
    assert service.episode == episode
    assert service.view(61)["deadline"] == 121


def test_display_uses_coherent_kernel_state_and_power_when_sources_disagree():
    from karbaal_guardian.core import display_measurements

    readings = {
        Source.SYSFS: Battery("BAT0", {"state": "Not charging", "power_W": 0.0}),
        Source.UPOWER: Battery("BAT0", {"state": "Discharging", "power_W": 0.795}),
    }
    assert display_measurements(readings)["state"] == ("Not charging", Source.SYSFS)
    assert display_measurements(readings)["power_W"] == (0.0, Source.SYSFS)
    readings[Source.SYSFS] = replace(readings[Source.SYSFS], measurements={"state": "Not charging"})
    assert "power_W" not in display_measurements(readings)


def test_upower_owner_change_discards_in_flight_snapshot():
    from concurrent.futures import Future

    pytest.importorskip("gi")
    from karbaal_guardian.live import LiveMonitor

    class Adapter:
        def snapshot(self):
            return snapshot()

    reads = []
    restarts = []
    monitor = LiveMonitor(Adapter(), reads.append, source_restarted=lambda: restarts.append(True))
    old: Future[Report] = Future()
    old.set_result(snapshot())
    try:
        monitor.set_paused(True)
        monitor._owner_changed()
        monitor._complete(old, 0)
        assert not reads
        assert restarts == [True]
        latest: Future[Report] = Future()
        latest.set_result(snapshot(ac=True))
        monitor._complete(latest, monitor.generation)
        assert reads[0].external_power is True
    finally:
        monitor.close()
