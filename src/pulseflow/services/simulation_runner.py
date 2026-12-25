"""Connect scenario selection and milestone scheduling to a local target."""

from __future__ import annotations

from pulseflow.domain.ports import TargetAdapter
from pulseflow.domain.simulation import ChatEvent, SimulatedEventKind, SimulatorStatus
from pulseflow.repositories.event_history_repository import EventHistoryRepository
from pulseflow.services.scenario_engine import EventCounter, ScenarioEngine


class SimulationRunner:
    """Drive one scenario against one verified target; one tick may yield many chat events."""

    def __init__(
        self,
        engine: ScenarioEngine,
        target: TargetAdapter,
        scenario_id: int,
        sender: str = "Simulated participant",
        counter: EventCounter | None = None,
        event_history: EventHistoryRepository | None = None,
    ) -> None:
        if isinstance(scenario_id, bool) or not isinstance(scenario_id, int) or scenario_id <= 0:
            raise ValueError("Scenario ID must be a positive integer")
        if not isinstance(sender, str) or not sender.strip():
            raise ValueError("Sender cannot be empty")
        self.engine = engine
        self.target = target
        self.scenario_id = scenario_id
        self.sender = sender.strip()
        self.counter = counter or EventCounter()
        self.event_history = event_history
        self._expected_identity = target.identify()
        self._started = False
        self._failed = False

    def start(self) -> None:
        """Start only the target whose identity was captured when this run was created."""
        if self._started:
            raise RuntimeError("Simulation runner has already been started")
        self._verify_target()
        current_state = self.target.current_state()
        if current_state is not SimulatorStatus.READY:
            raise RuntimeError(
                f"Target is not ready to start (current state: {current_state.value})"
            )
        self.target.start()
        try:
            self._verify_target()
            if self.target.current_state() is not SimulatorStatus.RUNNING:
                raise RuntimeError("Target did not enter the running state")
        except Exception:
            self.target.stop()
            raise
        self._started = True

    def emit_next(self) -> tuple[ChatEvent, ...]:
        """Emit all milestone events due on this tick, then its selected scenario message."""
        if self._failed:
            raise RuntimeError("Simulation runner is terminal after a failed tick")
        self._require_running_target()
        event_number = self.counter.value + 1

        # Select first: an empty scenario must not consume a one-time milestone claim.
        selected_message = self.engine.select_message(self.scenario_id, event_number)
        due_milestones = self.engine.due_milestones_for_event(self.scenario_id, event_number)

        emitted: list[ChatEvent] = []
        event_index = 1
        try:
            for milestone in due_milestones:
                self._require_running_target()
                if milestone["repeat_every"] is None and not self.engine.claim_milestone(
                    int(milestone["id"]), event_number
                ):
                    continue
                event = ChatEvent(
                    target_id=self._expected_identity.target_id,
                    event_number=event_number,
                    event_index=event_index,
                    sender=self.sender,
                    message=str(milestone["message"]),
                    kind=SimulatedEventKind.MILESTONE,
                )
                emitted.append(self._emit_and_record(event))
                event_index += 1

            self._require_running_target()
            scenario_event = ChatEvent(
                target_id=self._expected_identity.target_id,
                event_number=event_number,
                event_index=event_index,
                sender=self.sender,
                message=str(selected_message["content"]),
                kind=SimulatedEventKind.MESSAGE,
            )
            emitted.append(self._emit_and_record(scenario_event))
        except Exception:
            # Partial output cannot be safely replayed by this in-memory runner.
            self._failed = True
            raise

        # Commit the tick only after every event for it has been recorded.
        self.counter.advance()
        return tuple(emitted)

    def stop(self) -> None:
        """Stop this run's target; stopped simulator instances cannot be restarted."""
        self.target.stop()
        self._started = False

    def _emit_and_record(self, event: ChatEvent) -> ChatEvent:
        emitted = self.target.emit_simulated_event(event)
        if self.event_history is not None:
            self.event_history.record_event(emitted)
        return emitted

    def _verify_target(self) -> None:
        if not self.target.verify(self._expected_identity):
            raise RuntimeError("Target identity verification failed")

    def _require_running_target(self) -> None:
        if not self._started or self.target.current_state() is not SimulatorStatus.RUNNING:
            raise RuntimeError("Simulation runner is not running")
        self._verify_target()
