"""Qt worker that runs one SimulationRunner outside the GUI thread."""

from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from pulseflow.domain.simulation import SafetyState
from pulseflow.services.simulation_runner import SimulationRunner


class SimulationWorker(QObject):
    """Run a target's simulation on a dedicated QThread with queued controls."""

    events_emitted = Signal(str, object)
    state_changed = Signal(str, str, str)
    error_occurred = Signal(str, str)
    finished = Signal(str)

    pause_requested = Signal()
    resume_requested = Signal()
    stop_requested = Signal()

    def __init__(
        self,
        target_id: str,
        runner: SimulationRunner,
        interval_ms: int = 1000,
    ) -> None:
        super().__init__()
        if not isinstance(target_id, str) or not target_id.strip():
            raise ValueError("Target ID cannot be empty")
        if isinstance(interval_ms, bool) or not isinstance(interval_ms, int) or interval_ms < 10:
            raise ValueError("Worker interval must be at least 10 milliseconds")
        self.target_id = target_id
        self.runner = runner
        self.interval_ms = interval_ms
        self._timer: QTimer | None = None
        self._finished = False
        self._last_state: tuple[str, str] | None = None
        self.pause_requested.connect(self.pause, Qt.ConnectionType.QueuedConnection)
        self.resume_requested.connect(self.resume, Qt.ConnectionType.QueuedConnection)
        self.stop_requested.connect(self.stop, Qt.ConnectionType.QueuedConnection)

    @Slot()
    def start(self) -> None:
        if self._finished:
            return
        try:
            self.runner.start()
        except Exception as exc:
            self._finish_with_error(exc)
            return
        self._timer = QTimer(self)
        self._timer.setInterval(self.interval_ms)
        self._timer.timeout.connect(self._tick)
        self._emit_state(force=True)
        self._timer.start()

    @Slot()
    def pause(self) -> None:
        if self._finished or self.runner.safety.state is not SafetyState.RUNNING:
            return
        try:
            self.runner.pause()
        except Exception as exc:
            self._finish_with_error(exc)
            return
        if self._timer is not None:
            self._timer.stop()
        self._emit_state()

    @Slot()
    def resume(self) -> None:
        if self._finished:
            return
        try:
            resumed = self.runner.resume()
        except Exception as exc:
            self._finish_with_error(exc)
            return
        if resumed:
            if self._timer is not None:
                self._timer.start()
        self._emit_state()

    @Slot()
    def stop(self) -> None:
        if self._finished:
            return
        if self._timer is not None:
            self._timer.stop()
        try:
            self.runner.stop()
        except Exception as exc:
            self.error_occurred.emit(self.target_id, str(exc))
            self._last_state = (SafetyState.ERROR.value, str(exc))
            self.state_changed.emit(self.target_id, SafetyState.ERROR.value, str(exc))
        else:
            self._emit_state(force=True)
        self._finish()

    @Slot()
    def _tick(self) -> None:
        if self._finished:
            return
        try:
            events = self.runner.emit_next()
        except Exception as exc:
            self._finish_with_error(exc)
            return
        if events:
            self.events_emitted.emit(self.target_id, events)
        self._emit_state()
        if self.runner.safety.state in {SafetyState.PAUSED, SafetyState.STOPPED}:
            if self._timer is not None:
                self._timer.stop()
            if self.runner.safety.state is SafetyState.STOPPED:
                self.stop()

    def _emit_state(self, force: bool = False) -> None:
        state = self.runner.safety.state
        reason = self.runner.safety.reason.value if self.runner.safety.reason else ""
        current = (state.value, reason)
        if force or current != self._last_state:
            self._last_state = current
            self.state_changed.emit(self.target_id, state.value, reason)

    def _finish_with_error(self, error: Exception) -> None:
        if self._timer is not None:
            self._timer.stop()
        message = str(error)
        reason = self.runner.safety.reason.value if self.runner.safety.reason else ""
        try:
            self.runner.stop()
        except Exception as cleanup_error:
            message = f"{message}; cleanup failed: {cleanup_error}"
        self.error_occurred.emit(self.target_id, message)
        self._last_state = (SafetyState.ERROR.value, reason or message)
        self.state_changed.emit(self.target_id, SafetyState.ERROR.value, reason or message)
        self._finish()

    def _finish(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.finished.emit(self.target_id)
