"""Domain models for isolated, local chat simulations."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class SimulatedEventKind(StrEnum):
    """Kinds of events supported by the built-in chat simulator."""

    MESSAGE = "message"
    MILESTONE = "milestone"


class SimulatorStatus(StrEnum):
    """Lifecycle status exposed by a local simulator instance."""

    READY = "ready"
    RUNNING = "running"
    STOPPED = "stopped"


@dataclass(frozen=True, slots=True)
class TargetIdentity:
    """Opaque identity for one simulator instance, not a host-machine fingerprint."""

    target_id: str
    instance_id: str
    environment_fingerprint: str
    adapter_name: str = "local-simulator"

    def __post_init__(self) -> None:
        for name in ("target_id", "instance_id", "environment_fingerprint", "adapter_name"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name.replace('_', ' ').capitalize()} cannot be empty")


@dataclass(frozen=True, slots=True)
class ChatEvent:
    """An immutable event displayed by a local simulator; never a public post."""

    target_id: str
    event_number: int
    sender: str
    message: str
    kind: SimulatedEventKind = SimulatedEventKind.MESSAGE
    event_id: str = field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    event_index: int = 1
    simulated: bool = field(default=True, init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.target_id, str) or not self.target_id.strip():
            raise ValueError("Target ID cannot be empty")
        if (
            isinstance(self.event_number, bool)
            or not isinstance(self.event_number, int)
            or self.event_number <= 0
        ):
            raise ValueError("Event number must be a positive integer")
        if (
            isinstance(self.event_index, bool)
            or not isinstance(self.event_index, int)
            or self.event_index <= 0
        ):
            raise ValueError("Event index must be a positive integer")
        if not isinstance(self.sender, str) or not self.sender.strip():
            raise ValueError("Sender cannot be empty")
        if not isinstance(self.message, str) or not self.message.strip():
            raise ValueError("Message cannot be empty")
        if not isinstance(self.kind, SimulatedEventKind):
            raise ValueError("Unsupported simulated event kind")
        if not isinstance(self.event_id, str) or not self.event_id.strip():
            raise ValueError("Event ID cannot be empty")
        if not isinstance(self.occurred_at, datetime):
            raise ValueError("Event timestamp must be a datetime")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("Event timestamp must be timezone-aware")


@dataclass(frozen=True, slots=True)
class ManagedTarget:
    """Read-only summary of one target registered with the target manager."""

    identity: TargetIdentity
    display_name: str
    status: SimulatorStatus
    event_count: int
    identity_verified: bool

    def __post_init__(self) -> None:
        if not isinstance(self.identity, TargetIdentity):
            raise ValueError("Managed target identity is invalid")
        if not isinstance(self.display_name, str) or not self.display_name.strip():
            raise ValueError("Managed target display name cannot be empty")
        if not isinstance(self.status, SimulatorStatus):
            raise ValueError("Managed target status is invalid")
        if (
            isinstance(self.event_count, bool)
            or not isinstance(self.event_count, int)
            or self.event_count < 0
        ):
            raise ValueError("Managed target event count must be a non-negative integer")
        if not isinstance(self.identity_verified, bool):
            raise ValueError("Managed target identity verification flag must be boolean")


class SafetyState(StrEnum):
    """Lifecycle state for one target's safety controller."""

    STOPPED = "stopped"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"


class SafetyReason(StrEnum):
    """Conditions that prevent a target from safely emitting another event."""

    TARGET_LOST = "target_lost"
    IDENTITY_MISMATCH = "identity_mismatch"
    ENVIRONMENT_CHANGED = "environment_changed"
    ADAPTER_ERROR = "adapter_error"
    EVENT_LIMIT_REACHED = "event_limit_reached"
    MANUAL_PAUSE = "manual_pause"
