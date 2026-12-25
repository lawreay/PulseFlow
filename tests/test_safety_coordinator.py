from __future__ import annotations

import pytest

from pulseflow.adapters.simulator import LocalSimulatorAdapter
from pulseflow.domain.simulation import SafetyState, SimulatorStatus
from pulseflow.safety import SafetyCoordinator, SafetyStateMachine


def register_running_target(coordinator: SafetyCoordinator, name: str):
    target = LocalSimulatorAdapter(name)
    machine = SafetyStateMachine(target.identify().target_id)
    coordinator.register_target(target, machine)
    assert machine.prepare(
        target_available=True,
        identity_matches=True,
        environment_matches=True,
        adapter_healthy=True,
    )
    machine.start()
    target.start()
    return target, machine


def test_emergency_stop_stops_every_registered_target_and_latches() -> None:
    coordinator = SafetyCoordinator()
    first, first_machine = register_running_target(coordinator, "First")
    second, second_machine = register_running_target(coordinator, "Second")

    with pytest.raises(RuntimeError, match="not currently latched"):
        coordinator.reset_emergency_stop()

    failures = coordinator.emergency_stop()

    assert failures == ()
    assert coordinator.emergency_stopped is True
    assert first.current_state() is SimulatorStatus.STOPPED
    assert second.current_state() is SimulatorStatus.STOPPED
    assert first_machine.state is SafetyState.STOPPED
    assert second_machine.state is SafetyState.STOPPED
    coordinator.reset_emergency_stop()
    assert coordinator.emergency_stopped is False


def test_emergency_stop_continues_when_one_adapter_stop_fails() -> None:
    coordinator = SafetyCoordinator()
    first, first_machine = register_running_target(coordinator, "First")
    second, second_machine = register_running_target(coordinator, "Second")
    first_id = first.identify().target_id
    original_stop = first.stop

    def fail_stop() -> None:
        raise RuntimeError("simulated stop failure")

    first.stop = fail_stop

    assert coordinator.emergency_stop() == (first_id,)
    assert coordinator.emergency_stopped is True
    assert first_machine.state is SafetyState.STOPPED
    assert second.current_state() is SimulatorStatus.STOPPED
    assert second_machine.state is SafetyState.STOPPED
    with pytest.raises(RuntimeError, match="has not reached a stopped state"):
        coordinator.reset_emergency_stop()

    first.stop = original_stop
    first.stop()
    coordinator.reset_emergency_stop()
    assert coordinator.emergency_stopped is False


def test_latched_emergency_stop_blocks_registration_until_reset() -> None:
    coordinator = SafetyCoordinator()
    target, _ = register_running_target(coordinator, "First")
    coordinator.emergency_stop()

    new_target = LocalSimulatorAdapter("New target")
    new_machine = SafetyStateMachine(new_target.identify().target_id)
    with pytest.raises(RuntimeError, match="emergency stop is latched"):
        coordinator.register_target(new_target, new_machine)

    coordinator.reset_emergency_stop()
    coordinator.register_target(new_target, new_machine)
    assert new_target.identify().target_id in coordinator.target_ids
    assert target.current_state() is SimulatorStatus.STOPPED


def test_registration_rejects_mismatched_and_duplicate_targets() -> None:
    coordinator = SafetyCoordinator()
    target = LocalSimulatorAdapter("First")
    wrong_machine = SafetyStateMachine("wrong-target")

    with pytest.raises(ValueError, match="does not match"):
        coordinator.register_target(target, wrong_machine)

    machine = SafetyStateMachine(target.identify().target_id)
    coordinator.register_target(target, machine)
    with pytest.raises(ValueError, match="already registered"):
        coordinator.register_target(target, machine)

    closed_target = LocalSimulatorAdapter("Closed target")
    closed_machine = SafetyStateMachine(closed_target.identify().target_id)
    closed_machine.stop()
    with pytest.raises(ValueError, match="closed safety machine"):
        coordinator.register_target(closed_target, closed_machine)


def test_target_can_only_be_unregistered_after_both_parts_stop() -> None:
    coordinator = SafetyCoordinator()
    target = LocalSimulatorAdapter("Temporary")
    machine = SafetyStateMachine(target.identify().target_id)
    coordinator.register_target(target, machine)

    with pytest.raises(RuntimeError, match="adapter is stopped"):
        coordinator.unregister_target(machine.target_id)

    target.stop()
    machine.stop()
    coordinator.unregister_target(machine.target_id)
    assert coordinator.target_ids == ()
    with pytest.raises(KeyError, match="not registered"):
        coordinator.get_state_machine(machine.target_id)
