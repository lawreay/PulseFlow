"""Connect scenario selection, durable history, and per-target safety to a local target."""

from __future__ import annotations

from dataclasses import dataclass

from pulseflow.domain.ports import TargetAdapter
from pulseflow.domain.simulation import (
    ChatEvent,
    SafetyReason,
    SafetyState,
    SimulatedEventKind,
    SimulatorStatus,
)
from pulseflow.repositories.event_history_repository import EventHistoryRepository
from pulseflow.safety import SafetyCoordinator, SafetyStateMachine
from pulseflow.services.scenario_engine import EventCounter, ScenarioEngine


@dataclass(frozen=True, slots=True)
class _PendingEvent:
    event: ChatEvent
    milestone_id: int | None = None
    one_time: bool = False
    milestone_snapshot: dict[str, object] | None = None


class SimulationRunner:
    """Drive one scenario against one verified target with resumable, safety-checked ticks."""

    def __init__(
        self,
        engine: ScenarioEngine,
        target: TargetAdapter,
        scenario_id: int,
        sender: str = "Simulated participant",
        counter: EventCounter | None = None,
        event_history: EventHistoryRepository | None = None,
        max_events: int | None = None,
        safety: SafetyStateMachine | None = None,
        coordinator: SafetyCoordinator | None = None,
    ) -> None:
        if isinstance(scenario_id, bool) or not isinstance(scenario_id, int) or scenario_id <= 0:
            raise ValueError("Scenario ID must be a positive integer")
        if not isinstance(sender, str) or not sender.strip():
            raise ValueError("Sender cannot be empty")
        if safety is not None and max_events is not None:
            raise ValueError("Pass either a safety machine or max_events, not both")
        self.engine = engine
        self.target = target
        self.scenario_id = scenario_id
        self.sender = sender.strip()
        self.counter = counter or EventCounter()
        self.event_history = event_history
        self._expected_identity = target.identify()
        self.safety = safety or SafetyStateMachine(
            self._expected_identity.target_id,
            max_events=max_events,
        )
        if self.safety.target_id != self._expected_identity.target_id:
            raise ValueError("Safety machine target ID does not match the adapter")
        if self.safety.is_closed or self.safety.state is not SafetyState.STOPPED:
            raise ValueError("Runner requires a new, unprepared safety state machine")
        self.coordinator = coordinator
        self._registered = False
        if self.coordinator is not None:
            self.coordinator.register_target(self.target, self.safety)
            self._registered = True
        self._started = False
        self._failed = False
        self._pending_events: tuple[_PendingEvent, ...] | None = None
        self._pending_index = 0

    def start(self) -> None:
        """Verify and prepare the target, then explicitly start its safety state machine."""
        if self._started:
            raise RuntimeError("Simulation runner has already been started")
        current_state = self.target.current_state()
        if current_state is not SimulatorStatus.READY:
            raise RuntimeError(
                f"Target is not ready to start (current state: {current_state.value})"
            )
        if self.safety.is_closed:
            raise RuntimeError("Safety state machine is closed")
        if not self.safety.prepare(**self._safety_checks(require_running=False)):
            reason = self.safety.reason
            self._abort_start()
            detail = reason.value if reason else "unknown"
            raise RuntimeError(f"Safety startup checks failed: {detail}")
        try:
            self.target.start()
            checks = self._safety_checks(require_running=True)
            reason = self._reason_for_checks(checks)
            if reason is not None:
                raise RuntimeError(f"Safety verification failed after target start: {reason.value}")
            self.safety.start()
            self._started = True
        except Exception:
            self.safety.fail(SafetyReason.ADAPTER_ERROR)
            self._abort_start()
            raise

    def emit_next(self) -> tuple[ChatEvent, ...]:
        """Emit or resume one tick; a safety pause preserves its remaining events."""
        if self._failed:
            raise RuntimeError("Simulation runner is terminal after a failed tick")
        if not self._started:
            raise RuntimeError("Simulation runner is not running")
        if self.safety.state is not SafetyState.RUNNING:
            return ()
        if self._pending_events is None:
            self._prepare_pending_tick()

        emitted: list[ChatEvent] = []
        assert self._pending_events is not None
        while self._pending_index < len(self._pending_events):
            if not self._require_running_target():
                break
            pending = self._pending_events[self._pending_index]
            try:
                if pending.one_time and pending.milestone_id is not None:
                    if not self.engine.claim_milestone(
                        pending.milestone_id,
                        pending.event.event_number,
                        expected_milestone=pending.milestone_snapshot,
                    ):
                        self._refresh_pending_milestones(pending.event.event_number)
                        continue
                emitted_event = self._emit_and_record(pending.event)
                self.safety.record_event()
            except Exception:
                self._failed = True
                self.safety.fail(SafetyReason.ADAPTER_ERROR)
                raise
            emitted.append(emitted_event)
            self._pending_index += 1
            if self.safety.state is not SafetyState.RUNNING and self._pending_index < len(
                self._pending_events
            ):
                break

        if self._pending_index >= len(self._pending_events):
            self.counter.advance()
            self._pending_events = None
            self._pending_index = 0
        return tuple(emitted)

    def pause(self) -> None:
        """Pause the active run; pending events remain queued for explicit resume."""
        self.safety.pause()

    def resume(self) -> bool:
        """Resume only after the target, identity, environment, and adapter re-verify."""
        if not self._started:
            return False
        return self.safety.resume(**self._safety_checks(require_running=True))

    def stop(self) -> None:
        """Stop the adapter and close this run; stopped targets cannot be restarted."""
        try:
            self.target.stop()
        finally:
            self.safety.stop()
            self._started = False
            if self.coordinator is not None and self._registered:
                if self.target.current_state() is SimulatorStatus.STOPPED:
                    self.coordinator.unregister_target(self._expected_identity.target_id)
                    self._registered = False

    def _prepare_pending_tick(self) -> None:
        event_number = self.counter.value + 1
        selected_message = self.engine.select_message(self.scenario_id, event_number)
        due_milestones = self.engine.due_milestones_for_event(self.scenario_id, event_number)
        pending: list[_PendingEvent] = []
        for event_index, milestone in enumerate(due_milestones, start=1):
            pending.append(
                _PendingEvent(
                    event=ChatEvent(
                        target_id=self._expected_identity.target_id,
                        event_number=event_number,
                        event_index=event_index,
                        sender=self.sender,
                        message=str(milestone["message"]),
                        kind=SimulatedEventKind.MILESTONE,
                    ),
                    milestone_id=int(milestone["id"]),
                    one_time=milestone["repeat_every"] is None,
                    milestone_snapshot=milestone,
                )
            )
        pending.append(
            _PendingEvent(
                event=ChatEvent(
                    target_id=self._expected_identity.target_id,
                    event_number=event_number,
                    event_index=len(due_milestones) + 1,
                    sender=self.sender,
                    message=str(selected_message["content"]),
                    kind=SimulatedEventKind.MESSAGE,
                )
            )
        )
        self._pending_events = tuple(pending)
        self._pending_index = 0

    def _refresh_pending_milestones(self, event_number: int) -> None:
        """Rebuild the un-emitted milestone queue after a concurrent edit."""
        assert self._pending_events is not None
        processed_ids = {
            item.milestone_id
            for item in self._pending_events[: self._pending_index]
            if item.milestone_id is not None
        }
        processed_count = len(processed_ids)
        message_event = self._pending_events[-1].event
        due = [
            item
            for item in self.engine.due_milestones_for_event(self.scenario_id, event_number)
            if int(item["id"]) not in processed_ids
        ]
        refreshed = [
            _PendingEvent(
                event=ChatEvent(
                    target_id=self._expected_identity.target_id,
                    event_number=event_number,
                    event_index=processed_count + index,
                    sender=self.sender,
                    message=str(milestone["message"]),
                    kind=SimulatedEventKind.MILESTONE,
                ),
                milestone_id=int(milestone["id"]),
                one_time=milestone["repeat_every"] is None,
                milestone_snapshot=milestone,
            )
            for index, milestone in enumerate(due, start=1)
        ]
        refreshed.append(
            _PendingEvent(
                event=ChatEvent(
                    target_id=message_event.target_id,
                    event_number=message_event.event_number,
                    event_index=processed_count + len(refreshed) + 1,
                    sender=message_event.sender,
                    message=message_event.message,
                    kind=message_event.kind,
                )
            )
        )
        self._pending_events = tuple(refreshed)
        self._pending_index = 0

    def _emit_and_record(self, event: ChatEvent) -> ChatEvent:
        emitted = self.target.emit_simulated_event(event)
        if self.event_history is not None:
            self.event_history.record_event(emitted)
        return emitted

    def _require_running_target(self) -> bool:
        if not self._started or self.safety.state is not SafetyState.RUNNING:
            return False
        return self.safety.authorize_event(**self._safety_checks(require_running=True))

    def _safety_checks(self, *, require_running: bool) -> dict[str, bool | None]:
        try:
            status = self.target.current_state()
            identity = self.target.identify()
            return {
                "target_available": status is not SimulatorStatus.STOPPED,
                "identity_matches": (
                    identity.target_id == self._expected_identity.target_id
                    and identity.instance_id == self._expected_identity.instance_id
                ),
                "environment_matches": (
                    identity.environment_fingerprint
                    == self._expected_identity.environment_fingerprint
                ),
                "adapter_healthy": (
                    status
                    is (SimulatorStatus.RUNNING if require_running else SimulatorStatus.READY)
                    and self.target.verify(self._expected_identity)
                ),
            }
        except Exception:
            return {
                "target_available": None,
                "identity_matches": None,
                "environment_matches": None,
                "adapter_healthy": False,
            }

    @staticmethod
    def _reason_for_checks(checks: dict[str, bool | None]) -> SafetyReason | None:
        if checks["target_available"] is not True:
            return SafetyReason.TARGET_LOST
        if checks["identity_matches"] is not True:
            return SafetyReason.IDENTITY_MISMATCH
        if checks["environment_matches"] is not True:
            return SafetyReason.ENVIRONMENT_CHANGED
        if checks["adapter_healthy"] is not True:
            return SafetyReason.ADAPTER_ERROR
        return None

    def _abort_start(self) -> None:
        try:
            self.target.stop()
        except Exception:
            pass
        self.safety.stop()
        if self.coordinator is not None:
            try:
                if self.target.current_state() is SimulatorStatus.STOPPED:
                    self.coordinator.unregister_target(self._expected_identity.target_id)
                    self._registered = False
            except Exception:
                pass
