"""Per-target, thread-safe fail-closed safety state machine."""

from __future__ import annotations

from threading import RLock

from pulseflow.domain.simulation import SafetyReason, SafetyState


class SafetyStateMachine:
    """Authorize simulated events only while every safety condition is satisfied."""

    def __init__(self, target_id: str, max_events: int | None = None) -> None:
        if not isinstance(target_id, str) or not target_id.strip():
            raise ValueError("Target ID cannot be empty")
        if max_events is not None and (
            isinstance(max_events, bool) or not isinstance(max_events, int) or max_events <= 0
        ):
            raise ValueError("Maximum event count must be a positive integer")
        self._target_id = target_id
        self._max_events = max_events
        self._state = SafetyState.STOPPED
        self._reason: SafetyReason | None = None
        self._event_count = 0
        self._prepared = False
        self._closed = False
        self._lock = RLock()

    @property
    def target_id(self) -> str:
        return self._target_id

    @property
    def max_events(self) -> int | None:
        return self._max_events

    @property
    def state(self) -> SafetyState:
        with self._lock:
            return self._state

    @property
    def reason(self) -> SafetyReason | None:
        with self._lock:
            return self._reason

    @property
    def event_count(self) -> int:
        with self._lock:
            return self._event_count

    @property
    def is_closed(self) -> bool:
        with self._lock:
            return self._closed

    @property
    def can_emit(self) -> bool:
        with self._lock:
            return self._state is SafetyState.RUNNING

    def prepare(
        self,
        *,
        target_available: bool | None,
        identity_matches: bool | None,
        environment_matches: bool | None,
        adapter_healthy: bool | None,
    ) -> bool:
        """Enter READY only after all startup checks pass; failed startup enters ERROR."""
        with self._lock:
            if self._prepared or self._closed:
                raise RuntimeError("Safety state machine has already been prepared or closed")
            self._prepared = True
            reason = self._failure_reason(
                target_available,
                identity_matches,
                environment_matches,
                adapter_healthy,
            )
            if reason is not None:
                self._state = SafetyState.ERROR
                self._reason = reason
                self._closed = True
                return False
            self._state = SafetyState.READY
            return True

    def start(self) -> None:
        """Start a prepared target after an explicit caller action."""
        with self._lock:
            if self._state is not SafetyState.READY:
                raise RuntimeError("Safety state machine is not ready to start")
            self._state = SafetyState.RUNNING
            self._reason = None

    def authorize_event(
        self,
        *,
        target_available: bool | None,
        identity_matches: bool | None,
        environment_matches: bool | None,
        adapter_healthy: bool | None,
    ) -> bool:
        """Check all safety conditions immediately before one simulated event."""
        with self._lock:
            if self._state is not SafetyState.RUNNING:
                return False
            reason = self._failure_reason(
                target_available,
                identity_matches,
                environment_matches,
                adapter_healthy,
            )
            if (
                reason is None
                and self._max_events is not None
                and (self._event_count >= self._max_events)
            ):
                reason = SafetyReason.EVENT_LIMIT_REACHED
            if reason is not None:
                self._state = SafetyState.PAUSED
                self._reason = reason
                return False
            return True

    def record_event(self) -> int:
        """Count one successful emission and pause when the configured limit is reached."""
        with self._lock:
            if self._state is not SafetyState.RUNNING:
                raise RuntimeError("Cannot record an event unless the safety state is running")
            self._event_count += 1
            if self._max_events is not None and self._event_count >= self._max_events:
                self._state = SafetyState.PAUSED
                self._reason = SafetyReason.EVENT_LIMIT_REACHED
            return self._event_count

    def pause(self, reason: SafetyReason = SafetyReason.MANUAL_PAUSE) -> None:
        """Pause a running target; resumption always requires an explicit checked call."""
        with self._lock:
            if self._state is not SafetyState.RUNNING:
                raise RuntimeError("Only a running safety state can be paused")
            if not isinstance(reason, SafetyReason):
                raise ValueError("Pause reason is invalid")
            self._state = SafetyState.PAUSED
            self._reason = reason

    def resume(
        self,
        *,
        target_available: bool | None,
        identity_matches: bool | None,
        environment_matches: bool | None,
        adapter_healthy: bool | None,
    ) -> bool:
        """Resume only after explicit action and successful re-verification."""
        with self._lock:
            if self._state is not SafetyState.PAUSED:
                return False
            if self._reason is SafetyReason.EVENT_LIMIT_REACHED:
                return False
            reason = self._failure_reason(
                target_available,
                identity_matches,
                environment_matches,
                adapter_healthy,
            )
            if reason is not None:
                self._reason = reason
                return False
            self._state = SafetyState.RUNNING
            self._reason = None
            return True

    def fail(self, reason: SafetyReason = SafetyReason.ADAPTER_ERROR) -> None:
        """Move to terminal ERROR after an unrecoverable safety or adapter failure."""
        with self._lock:
            if self._closed or self._state is SafetyState.STOPPED:
                return
            if not isinstance(reason, SafetyReason):
                raise ValueError("Failure reason is invalid")
            self._state = SafetyState.ERROR
            self._reason = reason
            self._closed = True

    def stop(self) -> None:
        """Close this run permanently; a new run requires a new state machine."""
        with self._lock:
            self._state = SafetyState.STOPPED
            self._reason = None
            self._closed = True

    @staticmethod
    def _failure_reason(
        target_available: bool | None,
        identity_matches: bool | None,
        environment_matches: bool | None,
        adapter_healthy: bool | None,
    ) -> SafetyReason | None:
        if target_available is not True:
            return SafetyReason.TARGET_LOST
        if identity_matches is not True:
            return SafetyReason.IDENTITY_MISMATCH
        if environment_matches is not True:
            return SafetyReason.ENVIRONMENT_CHANGED
        if adapter_healthy is not True:
            return SafetyReason.ADAPTER_ERROR
        return None
