"""Manage independent in-memory local simulator targets."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from pulseflow.adapters.simulator import LocalSimulatorAdapter
from pulseflow.domain.ports import TargetAdapter
from pulseflow.domain.simulation import ManagedTarget, SimulatorStatus, TargetIdentity


@dataclass(slots=True)
class _TargetEntry:
    adapter: TargetAdapter
    identity: TargetIdentity
    display_name: str


class TargetManager:
    """Own a registry of isolated local simulator instances."""

    def __init__(
        self,
        adapter_factory: Callable[[str], TargetAdapter] | None = None,
    ) -> None:
        self._adapter_factory = adapter_factory or LocalSimulatorAdapter
        self._targets: dict[str, _TargetEntry] = {}

    def create_target(self, display_name: str = "Local simulator") -> TargetAdapter:
        """Create and register a fresh READY target with a captured identity."""
        if not isinstance(display_name, str) or not display_name.strip():
            raise ValueError("Target display name cannot be empty")
        clean_name = display_name.strip()
        adapter = self._adapter_factory(clean_name)
        if not isinstance(adapter, TargetAdapter):
            raise TypeError("Target factory must return a TargetAdapter")
        identity = adapter.identify()
        if not isinstance(identity, TargetIdentity):
            raise TypeError("Target adapter returned an invalid identity")
        if adapter.current_state() is not SimulatorStatus.READY:
            raise ValueError("New targets must be in the ready state")
        if not adapter.verify(identity):
            raise RuntimeError("New target identity verification failed")
        if identity.target_id in self._targets:
            raise ValueError("Target factory returned a duplicate target ID")
        self._targets[identity.target_id] = _TargetEntry(
            adapter=adapter,
            identity=identity,
            display_name=clean_name,
        )
        return adapter

    def get_target(self, target_id: str) -> TargetAdapter:
        """Return a registered target only while its captured identity still matches."""
        entry = self._get_entry(target_id)
        if not self._identity_matches(entry):
            raise RuntimeError("Target identity verification failed")
        return entry.adapter

    def verify_target(self, target_id: str) -> bool:
        """Verify the live adapter against the identity captured at registration."""
        entry = self._get_entry(target_id)
        return self._identity_matches(entry)

    def list_targets(self) -> tuple[ManagedTarget, ...]:
        """Return immutable snapshots; callers cannot mutate the manager registry."""
        return tuple(
            ManagedTarget(
                identity=entry.identity,
                display_name=entry.display_name,
                status=entry.adapter.current_state(),
                event_count=len(getattr(entry.adapter, "events", ())),
                identity_verified=self._identity_matches(entry),
            )
            for entry in self._targets.values()
        )

    def remove_target(self, target_id: str) -> ManagedTarget:
        """Remove an idle target; a running target must be stopped by its owner first."""
        entry = self._get_entry(target_id)
        status = entry.adapter.current_state()
        if status is SimulatorStatus.RUNNING:
            raise RuntimeError("Cannot remove a running target; stop it first")
        snapshot = ManagedTarget(
            identity=entry.identity,
            display_name=entry.display_name,
            status=status,
            event_count=len(getattr(entry.adapter, "events", ())),
            identity_verified=self._identity_matches(entry),
        )
        del self._targets[target_id]
        return snapshot

    def _get_entry(self, target_id: str) -> _TargetEntry:
        if not isinstance(target_id, str) or not target_id.strip():
            raise ValueError("Target ID cannot be empty")
        try:
            return self._targets[target_id]
        except KeyError as exc:
            raise KeyError(f"Target not found: {target_id}") from exc

    @staticmethod
    def _identity_matches(entry: _TargetEntry) -> bool:
        try:
            return (
                entry.adapter.identify() == entry.identity
                and entry.adapter.verify(entry.identity)
            )
        except Exception:
            return False
