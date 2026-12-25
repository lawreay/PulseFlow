"""Ports implemented by simulation target adapters."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pulseflow.domain.simulation import ChatEvent, SimulatorStatus, TargetIdentity


@runtime_checkable
class TargetAdapter(Protocol):
    """Contract required by orchestration code to control one isolated target."""

    @property
    def events(self) -> tuple[ChatEvent, ...]:
        """Return an immutable snapshot of this target's local event history."""
        ...

    def identify(self) -> TargetIdentity:
        """Return the adapter's immutable target identity."""
        ...

    def verify(self, expected_identity: TargetIdentity) -> bool:
        """Confirm that the current target still matches the expected identity."""
        ...

    def start(self) -> None:
        """Explicitly activate a target that is ready to run."""
        ...

    def emit_simulated_event(self, event: ChatEvent) -> ChatEvent:
        """Emit one explicitly simulated event to the local target."""
        ...

    def current_state(self) -> SimulatorStatus:
        """Return the target's current state."""
        ...

    def stop(self) -> None:
        """Stop the target and reject further events."""
        ...
