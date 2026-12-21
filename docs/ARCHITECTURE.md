# PulseFlow — Architecture

## Approach
Use a small layered application with explicit interfaces. Keep UI, persistence, simulation rules, and target adapters separate. GUI widgets must not execute simulation logic or SQL directly.

## Proposed package layout
    src/pulseflow/
      app/                 Application composition and lifecycle
      ui/                  PySide6 windows, views, and view models
      domain/              Entities and business rules
      services/            Import, category, scenario, simulation services
      persistence/         SQLite connection, schema, repositories
      adapters/simulator/  Built-in local chat simulator
      safety/              State machine and pause/stop policies

## Dependency direction
- UI calls application services.
- Services depend on domain contracts and repository interfaces.
- Persistence implements repository interfaces.
- Simulation services call a target adapter interface.
- Safety policy is checked before every simulated event.
- Domain code must not import PySide6 or platform-specific automation libraries.

## Core concepts
- Category: named collection of messages.
- Message: normalized text entry belonging to a category.
- ImportReport: immutable counts and row-level validation outcomes.
- Scenario: message selection policy plus milestone rules.
- Milestone: event-count trigger with one-time or repeating behaviour.
- Target: identity and state of a controlled simulator instance.
- SimulationRun: a run bound to one target and scenario.
- SafetyState: STOPPED, READY, RUNNING, PAUSED, ERROR.

## Persistence
SQLite is the V1 database. Use foreign keys, transactions, parameterized queries, and explicit migrations. Enforce uniqueness at the database layer using a normalized message key scoped to category. Never store platform passwords, cookies, or session tokens.

Initial tables: categories, messages, scenarios, scenario_categories, milestones, targets, simulation_runs, simulation_events, schema_migrations.

## Import pipeline
1. Parse candidate rows.
2. Validate format and required fields.
3. Normalize text using Unicode NFC and trim outer whitespace.
4. Drop blank rows.
5. Deduplicate within the incoming batch.
6. Insert transactionally using a database uniqueness constraint.
7. Return an ImportReport.

Do not lowercase stored message content. Use a separate normalized comparison key for duplicate detection.

## Target adapter contract
The V1 adapter is the built-in simulator. It exposes identify(), verify(expected_identity), emit_simulated_event(event), current_state(), and stop(). No generic public-web posting adapter is part of this product.

## Safety invariants
- No event is emitted unless target verification succeeds immediately beforehand.
- Unknown or mismatched identity fails closed.
- PAUSED and STOPPED states cannot emit events.
- Emergency stop takes precedence over queued work.
- Each target has an independent state machine.
- Environment/session identity changes pause that target.

## Concurrency
Start with a single Qt worker per active local simulator target only if needed for UI responsiveness. Use cooperative cancellation and bounded queues. Avoid a distributed scheduler or background service in V1.

## Testing
Unit-test normalization, import parsing, deduplication, milestone scheduling, and safety transitions. Integration-test temporary SQLite databases and the local simulator adapter. Keep business rules GUI-independent.
