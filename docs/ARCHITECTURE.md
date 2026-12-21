# PulseFlow — Architecture

## Approach
Use a small layered application with explicit interfaces. Keep UI, persistence, simulation rules, and target adapters separate. GUI widgets must not execute simulation logic or SQL directly.

## Package layout
    src/pulseflow/
      app/                 Application composition and lifecycle
      ui/                  PySide6 windows, views, and view models
      domain/              Entities and business rules
      services/            Import, category, scenario, simulation services
      persistence/         SQLite connection, schema, migrations
      repositories/        Data access
      adapters/simulator/  Built-in local chat simulator
      safety/              State machine and pause/stop policies

## Dependency direction
- UI calls application services.
- Services depend on domain contracts and repositories.
- Persistence implements repository operations.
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
SQLite is the V1 database. Connections enable foreign keys and a bounded busy timeout. Use parameterized queries, transactions, and explicit schema migrations. Enforce category-name uniqueness case-insensitively and message uniqueness per category using normalized comparison keys. Stored message content preserves original casing, punctuation, and emoji after outer whitespace is trimmed.

Phase 1 tables: categories, messages, schema_migrations. Later phases add scenario, milestone, target, run, and event tables through new migrations. Never store platform passwords, cookies, or session tokens.

## Import pipeline
1. Parse TXT lines or a CSV with one message/text column.
2. Reject ambiguous multi-column CSV files without an explicit message/text header.
3. Normalize message text using Unicode NFC and trim outer whitespace.
4. Count blank and invalid rows; deduplicate against stored messages and earlier rows in the same import.
5. Insert all valid rows in one transaction using the database uniqueness constraint.
6. Roll back the entire import on unexpected database errors.
7. Return an ImportReport with row counts and validation issues.

Do not lowercase stored message content. Use a separate case-folded comparison key for duplicate detection. Import and export support UTF-8 text and CSV.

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
