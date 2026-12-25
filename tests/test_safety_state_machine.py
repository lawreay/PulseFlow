from __future__ import annotations

import pytest

from pulseflow.domain.simulation import SafetyReason, SafetyState
from pulseflow.safety.state_machine import SafetyStateMachine


def prepare(machine: SafetyStateMachine) -> None:
    assert machine.prepare(
        target_available=True,
        identity_matches=True,
        environment_matches=True,
        adapter_healthy=True,
    )


def test_state_machine_requires_verified_prepare_and_explicit_start() -> None:
    machine = SafetyStateMachine("target-a")

    assert machine.state is SafetyState.STOPPED
    assert machine.can_emit is False
    with pytest.raises(RuntimeError, match="not ready"):
        machine.start()

    prepare(machine)
    assert machine.state is SafetyState.READY
    machine.start()
    assert machine.state is SafetyState.RUNNING
    assert machine.can_emit is True


def test_failed_startup_verification_enters_terminal_error() -> None:
    machine = SafetyStateMachine("target-a")

    prepared = machine.prepare(
        target_available=True,
        identity_matches=False,
        environment_matches=True,
        adapter_healthy=True,
    )
    assert prepared is False
    assert machine.state is SafetyState.ERROR
    assert machine.reason is SafetyReason.IDENTITY_MISMATCH
    with pytest.raises(RuntimeError, match="not ready"):
        machine.start()
    with pytest.raises(RuntimeError, match="already been prepared or closed"):
        machine.prepare(
            target_available=True,
            identity_matches=True,
            environment_matches=True,
            adapter_healthy=True,
        )


@pytest.mark.parametrize(
    ("checks", "reason"),
    [
        ({"target_available": False}, SafetyReason.TARGET_LOST),
        ({"identity_matches": False}, SafetyReason.IDENTITY_MISMATCH),
        ({"environment_matches": False}, SafetyReason.ENVIRONMENT_CHANGED),
        ({"adapter_healthy": False}, SafetyReason.ADAPTER_ERROR),
        ({"identity_matches": None}, SafetyReason.IDENTITY_MISMATCH),
    ],
)
def test_event_authorization_pauses_on_any_failed_or_unknown_check(checks, reason) -> None:
    machine = SafetyStateMachine("target-a")
    prepare(machine)
    machine.start()
    values = {
        "target_available": True,
        "identity_matches": True,
        "environment_matches": True,
        "adapter_healthy": True,
    }
    values.update(checks)

    assert machine.authorize_event(**values) is False
    assert machine.state is SafetyState.PAUSED
    assert machine.reason is reason
    assert machine.can_emit is False
    with pytest.raises(RuntimeError, match="unless the safety state is running"):
        machine.record_event()


def test_resume_requires_explicit_action_and_all_checks_to_pass() -> None:
    machine = SafetyStateMachine("target-a")
    prepare(machine)
    machine.start()
    machine.pause(SafetyReason.MANUAL_PAUSE)

    resumed_with_mismatch = machine.resume(
        target_available=True,
        identity_matches=False,
        environment_matches=True,
        adapter_healthy=True,
    )
    assert resumed_with_mismatch is False
    assert machine.state is SafetyState.PAUSED
    assert machine.reason is SafetyReason.IDENTITY_MISMATCH

    resumed_after_verification = machine.resume(
        target_available=True,
        identity_matches=True,
        environment_matches=True,
        adapter_healthy=True,
    )
    assert resumed_after_verification is True
    assert machine.state is SafetyState.RUNNING
    assert machine.reason is None


def test_event_limit_pauses_before_an_extra_event_and_cannot_resume() -> None:
    machine = SafetyStateMachine("target-a", max_events=2)
    prepare(machine)
    machine.start()

    assert machine.authorize_event(
        target_available=True,
        identity_matches=True,
        environment_matches=True,
        adapter_healthy=True,
    )
    assert machine.record_event() == 1
    assert machine.state is SafetyState.RUNNING

    assert machine.record_event() == 2
    assert machine.state is SafetyState.PAUSED
    assert machine.reason is SafetyReason.EVENT_LIMIT_REACHED
    resumed_after_limit = machine.resume(
        target_available=True,
        identity_matches=True,
        environment_matches=True,
        adapter_healthy=True,
    )
    assert resumed_after_limit is False


def test_error_and_stop_are_terminal() -> None:
    machine = SafetyStateMachine("target-a")
    prepare(machine)
    machine.start()
    machine.fail()

    assert machine.state is SafetyState.ERROR
    assert machine.reason is SafetyReason.ADAPTER_ERROR
    machine.stop()
    assert machine.state is SafetyState.STOPPED
    assert machine.can_emit is False
    with pytest.raises(RuntimeError, match="already been prepared or closed"):
        machine.prepare(
            target_available=True,
            identity_matches=True,
            environment_matches=True,
            adapter_healthy=True,
        )


def test_configuration_validation() -> None:
    with pytest.raises(ValueError, match="Target ID"):
        SafetyStateMachine(" ")
    with pytest.raises(ValueError, match="Maximum event count"):
        SafetyStateMachine("target-a", max_events=0)

    machine = SafetyStateMachine("target-a", max_events=3)
    with pytest.raises(AttributeError):
        machine.max_events = 100
    with pytest.raises(AttributeError):
        machine.target_id = "other-target"
