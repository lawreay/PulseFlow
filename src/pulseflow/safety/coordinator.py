"""Global emergency-stop coordination across registered local targets."""

from __future__ import annotations

from dataclasses import dataclass
from threading import RLock

from pulseflow.domain.ports import TargetAdapter
from pulseflow.domain.simulation import SafetyState, SimulatorStatus
from pulseflow.safety.state_machine import SafetyStateMachine


@dataclass(frozen=True, slots=True)
class _SafetyRegistration:
    adapter: TargetAdapter
    machine: SafetyStateMachine


class SafetyCoordinator:
    """Latch and apply an emergency stop across every registered target."""

    def __init__(self) -> None:
        self._targets: dict[str, _SafetyRegistration] = {}
        self._emergency_stopped = False
        self._lock = RLock()

    @property
    def emergency_stopped(self) -> bool:
        with self._lock:
            return self._emergency_stopped

    @property
    def target_ids(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._targets)

    def register_target(
        self,
        adapter: TargetAdapter,
        machine: SafetyStateMachine,
    ) -> None:
        """Register one READY adapter and its matching per-target safety machine."""
        if not isinstance(adapter, TargetAdapter):
            raise TypeError("Target must implement the TargetAdapter protocol")
        identity = adapter.identify()
        target_id = identity.target_id
        if machine.target_id != target_id:
            raise ValueError("Safety machine target ID does not match the adapter")
        if not adapter.verify(identity):
            raise RuntimeError("Target identity verification failed during registration")
        if adapter.current_state() is not SimulatorStatus.READY:
            raise ValueError("Only READY targets can be registered")
        if machine.is_closed:
            raise ValueError("Cannot register a closed safety machine")
        if machine.state not in {SafetyState.STOPPED, SafetyState.READY}:
            raise ValueError("Safety machine must be STOPPED or READY when registered")
        with self._lock:
            if self._emergency_stopped:
                raise RuntimeError("Cannot register targets while emergency stop is latched")
            if target_id in self._targets:
                raise ValueError(f"Target is already registered: {target_id}")
            self._targets[target_id] = _SafetyRegistration(adapter, machine)

    def get_state_machine(self, target_id: str) -> SafetyStateMachine:
        """Return the safety machine registered for a target."""
        with self._lock:
            try:
                return self._targets[target_id].machine
            except KeyError as exc:
                raise KeyError(f"Target not registered: {target_id}") from exc

    def unregister_target(self, target_id: str) -> None:
        """Remove a target only after both adapter and safety machine are stopped."""
        with self._lock:
            try:
                registration = self._targets[target_id]
            except KeyError as exc:
                raise KeyError(f"Target not registered: {target_id}") from exc
            if registration.adapter.current_state() is not SimulatorStatus.STOPPED:
                raise RuntimeError("Cannot unregister a target until its adapter is stopped")
            if registration.machine.state is not SafetyState.STOPPED:
                raise RuntimeError("Cannot unregister a target until its safety machine is stopped")
            del self._targets[target_id]

    def emergency_stop(self) -> tuple[str, ...]:
        """Latch the global stop and stop every adapter, continuing after individual failures.

        Returns target IDs whose adapter stop operation raised an exception.
        Every associated safety machine is stopped regardless of adapter failures.
        """
        with self._lock:
            self._emergency_stopped = True
            registrations = tuple(self._targets.items())

        failures: list[str] = []
        for target_id, registration in registrations:
            try:
                registration.adapter.stop()
            except Exception:
                failures.append(target_id)
            finally:
                registration.machine.stop()
        return tuple(failures)

    def reset_emergency_stop(self) -> None:
        """Clear the latch only after every registered adapter and machine is stopped."""
        with self._lock:
            if not self._emergency_stopped:
                raise RuntimeError("Emergency stop is not currently latched")
            for target_id, registration in self._targets.items():
                try:
                    adapter_stopped = (
                        registration.adapter.current_state() is SimulatorStatus.STOPPED
                    )
                except Exception as exc:
                    raise RuntimeError(
                        f"Cannot verify stopped state for target: {target_id}"
                    ) from exc
                if not adapter_stopped or registration.machine.state is not SafetyState.STOPPED:
                    raise RuntimeError(f"Target has not reached a stopped state: {target_id}")
            self._emergency_stopped = False
