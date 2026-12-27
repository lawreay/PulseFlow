"""Deterministic scenario message selection and milestone scheduling."""

from __future__ import annotations

import random

from pulseflow.repositories.library_repository import LibraryRepository
from pulseflow.repositories.scenario_repository import ScenarioRepository


class EventCounter:
    """A small monotonic counter for simulated events."""

    def __init__(self, initial: int = 0) -> None:
        if isinstance(initial, bool) or not isinstance(initial, int) or initial < 0:
            raise ValueError("Initial event count must be a non-negative integer")
        self._value = initial

    @property
    def value(self) -> int:
        return self._value

    def advance(self, amount: int = 1) -> int:
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            raise ValueError("Event increment must be a positive integer")
        self._value += amount
        return self._value


class ScenarioEngine:
    """Resolves scenario messages and milestones without external side effects."""

    def __init__(self, scenarios: ScenarioRepository, library: LibraryRepository) -> None:
        self.scenarios = scenarios
        self.library = library

    def select_message(self, scenario_id: int, event_number: int) -> dict[str, object]:
        if isinstance(event_number, bool) or not isinstance(event_number, int) or event_number <= 0:
            raise ValueError("Event number must be a positive integer")
        scenario = self.scenarios.get_scenario(scenario_id)
        category_ids = self.scenarios.list_category_ids(scenario_id)
        messages = [
            message
            for category_id in category_ids
            for message in self.library.list_messages(category_id)
        ]
        if not messages:
            raise ValueError("Scenario categories have no messages")
        if scenario["selection_mode"] == "sequential":
            index = (event_number - 1) % len(messages)
        else:
            rng = random.Random(f"{scenario['seed']}:{event_number}")
            index = rng.randrange(len(messages))
        return messages[index]

    def due_milestones_for_event(
        self, scenario_id: int, event_number: int
    ) -> list[dict[str, object]]:
        if isinstance(event_number, bool) or not isinstance(event_number, int) or event_number <= 0:
            raise ValueError("Event number must be a positive integer")
        return self.scenarios.due_milestones_for_event(scenario_id, event_number)

    def claim_milestone(
        self,
        milestone_id: int,
        event_number: int,
        expected_milestone: dict[str, object] | None = None,
    ) -> bool:
        if isinstance(event_number, bool) or not isinstance(event_number, int) or event_number <= 0:
            raise ValueError("Event number must be a positive integer")
        return self.scenarios.claim_milestone(
            milestone_id,
            event_number,
            expected_milestone=expected_milestone,
        )

    def milestones_for_event(self, scenario_id: int, event_number: int) -> list[dict[str, object]]:
        if isinstance(event_number, bool) or not isinstance(event_number, int) or event_number <= 0:
            raise ValueError("Event number must be a positive integer")
        return self.scenarios.milestones_for_event(scenario_id, event_number)
