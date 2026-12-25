"""Thread-safe in-memory chat target used for safe, deterministic simulations."""

from __future__ import annotations

import hashlib
from threading import RLock
from uuid import uuid4

from pulseflow.domain.simulation import ChatEvent, SimulatorStatus, TargetIdentity


class LocalSimulatorAdapter:
    """A single isolated target with immutable identity and local event history."""

    def __init__(self, display_name: str = "Local simulator") -> None:
        clean_name = display_name.strip()
        if not clean_name:
            raise ValueError("Simulator display name cannot be empty")
        instance_id = str(uuid4())
        fingerprint_source = f"pulseflow-local-simulator:v1:{clean_name}"
        environment_fingerprint = hashlib.sha256(fingerprint_source.encode("utf-8")).hexdigest()
        self._identity = TargetIdentity(
            target_id=str(uuid4()),
            instance_id=instance_id,
            environment_fingerprint=environment_fingerprint,
        )
        self._display_name = clean_name
        self._status = SimulatorStatus.READY
        self._events: list[ChatEvent] = []
        self._lock = RLock()

    @property
    def display_name(self) -> str:
        return self._display_name

    @property
    def events(self) -> tuple[ChatEvent, ...]:
        """Return a consistent snapshot so callers cannot mutate local history."""
        with self._lock:
            return tuple(self._events)

    def identify(self) -> TargetIdentity:
        """Return this instance's opaque identity."""
        with self._lock:
            return self._identity

    def verify(self, expected_identity: TargetIdentity) -> bool:
        """Verify the complete identity; unknown or mismatched identities fail closed."""
        with self._lock:
            return (
                isinstance(expected_identity, TargetIdentity)
                and expected_identity == self._identity
            )

    def start(self) -> None:
        """Explicitly activate this simulator. A stopped instance is terminal."""
        with self._lock:
            if self._status is not SimulatorStatus.READY:
                raise RuntimeError(f"Cannot start simulator while it is {self._status.value}")
            self._status = SimulatorStatus.RUNNING

    def emit_simulated_event(self, event: ChatEvent) -> ChatEvent:
        """Append an event only when running and in increasing event/index order."""
        with self._lock:
            if self._status is not SimulatorStatus.RUNNING:
                raise RuntimeError("Simulator is not running")
            if event.target_id != self._identity.target_id:
                raise ValueError("Event target identity does not match this simulator")
            if self._events:
                previous = self._events[-1]
                if (event.event_number, event.event_index) <= (
                    previous.event_number,
                    previous.event_index,
                ):
                    raise ValueError("Event numbers and indexes must increase monotonically")
            self._events.append(event)
            return event

    def current_state(self) -> SimulatorStatus:
        """Return the current local simulator lifecycle state."""
        with self._lock:
            return self._status

    def stop(self) -> None:
        """Stop this instance without deleting its event history."""
        with self._lock:
            self._status = SimulatorStatus.STOPPED
