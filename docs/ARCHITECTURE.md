# PulseFlow — Architecture

## Approach
Use a small layered application with explicit interfaces. Keep UI, persistence, simulation rules, and target adapters separate. GUI widgets must not execute simulation logic or SQL directly.

## Package layout
    src/pulseflow/
      app/                 Application composition and lifecycle
      ui/                  PySide6 windows, views, and view models
      domain/              Entities, business rules, and adapter ports
      services/            Import, category, scenario, simulation services
      persistence/         SQLite connection, schema, migrations
      repositories/        Data access
      adapters/simulator/  Built-in local chat simulator
      safety/              State machine and pause/stop policies

## Dependency direction
- UI calls application services.
- Services depend on domain contracts and repositories.
- Persistence implements repositories.
- Simulation services depend on the domain `TargetAdapter` protocol, not a concrete adapter.
- Safety policy is checked before every simulated event by the orchestration layer.
- Domain code must not import PySide6 or platform-specific automation libraries.

## Core concepts
- Category: named collection of messages.
- Message: normalized text entry belonging to a category.
- ImportReport: immutable counts and row-level validation outcomes.
- Scenario: named configuration bound to an ordered collection of one or more message categories and a selection policy.
- Milestone: named event-count rule with message content, enabled state, priority, and one-time or repeating behaviour.
- EventCounter: monotonic in-memory count used by the engine; persisted run state belongs to a later phase.
- TargetIdentity: immutable opaque identity for one simulator instance, including a unique instance ID and environment fingerprint.
- ChatEvent: immutable, timestamped, target-bound event that is always marked simulated. `event_number` is the simulated tick; `event_index` orders multiple chat events emitted on that tick.
- TargetAdapter: domain protocol for identifying, verifying, starting, emitting to, reading state from, and stopping one target.
- SimulationRunner: connects one scenario engine to one captured target identity; it emits due milestones by priority followed by the scenario-selected message.
- TargetManager: owns independent local simulator adapters, captures their identities, and exposes read-only target snapshots.
- SafetyState: STOPPED, READY, RUNNING, PAUSED, ERROR, managed independently for each target.
- SafetyReason: explicit fail-closed cause for a pause or error, including target loss, identity mismatch, environment change, adapter error, event limit, or manual pause.

## Persistence
SQLite is the V1 database. Connections enable foreign keys and a bounded busy timeout. Use parameterized queries, transactions, and explicit schema migrations. Enforce category-name uniqueness case-insensitively and message uniqueness per category using normalized comparison keys. Stored message content preserves original casing, punctuation, and emoji after outer whitespace is trimmed.

Phase 1 tables: categories, messages, schema_migrations. Phase 2 migrations 2 and 3 add scenarios and milestones plus milestone message content, enabled state, and integer priority. Migration 4 adds ordered scenario_categories associations and milestone_firings. Migration 5 adds target-scoped simulated event history with immutable event IDs and unique per-target event ordering. Existing scenarios are backfilled with their original category as position zero, preserving compatibility with existing databases and callers. Scenarios are uniquely named case-insensitively; category associations are unique per scenario and ordered by position. Deleting a category cascades to its scenarios when it is the legacy primary category, and removes secondary associations when it is not. Deleting a scenario cascades to its milestones and firing records.

Higher priority milestone values are returned first. A milestone with a null repeat interval is one-time: the repository atomically inserts its milestone ID into milestone_firings before returning it. The primary key makes concurrent or repeated lookups idempotent, so a one-time milestone is returned at most once across application restarts. A positive repeat interval fires at the trigger and each interval thereafter. Disabled milestones are never returned as due. Repeating milestones are evaluated for each event number; run-specific repeat history belongs to persisted simulation-run state in a later phase. Editing a milestone resets its one-time firing record so the revised configuration can run again. Never store platform passwords, cookies, or session tokens.

## Import pipeline
1. Parse TXT lines or a CSV with one message/text column.
2. Reject ambiguous multi-column CSV files without an explicit message/text header.
3. Normalize message text using Unicode NFC and trim outer whitespace.
4. Count blank and invalid rows; deduplicate against stored messages and earlier rows in the same import.
5. Insert all valid rows in one transaction using the database uniqueness constraint.
6. Roll back the entire import on unexpected database errors.
7. Return an ImportReport with row counts and validation issues.

Do not lowercase stored message content. Use a separate case-folded comparison key for duplicate detection. Import and export support UTF-8 text and CSV.

## Scenario engine and runner
- A scenario selects from the combined message sequence of its ordered categories; messages within each category retain repository order.
- Sequential selection maps event 1 to the first combined message and wraps after the final message.
- Seeded-random selection derives a deterministic choice from the scenario seed and event number. It does not depend on prior calls or mutable random-generator state.
- The legacy milestone lookup claims one-time milestones transactionally when returned. The simulation runner instead lists due milestones without claiming them, then atomically claims each one immediately before its individual emission. A failed target verification does not consume later milestone claims.
- Repeating milestones are due at the trigger event and each configured interval thereafter.
- Due milestones are ordered by descending priority, then trigger event and creation order; disabled milestones are excluded.
- Each runner tick selects the scenario message first, then resolves due milestones. This avoids claiming a one-time milestone if the scenario has no selectable messages.
- Every due milestone is emitted in priority order before the normal scenario message. These events share the tick's event number and receive increasing event indexes, preserving every due milestone without inventing extra simulated ticks.
- The runner captures target identity at construction and verifies it before start and immediately before every emitted event. Unknown or mismatched identity pauses the run; after conditions clear, an explicit resume continues the pending tick without replaying prior events.
- EventCounter advances once per completed runner tick, not once per chat event. If a safety pause interrupts a multi-event tick, the remaining events stay pending and resume at their original event indexes.
- A tick advances the counter only after all its events are recorded. A target/identity/environment safety pause preserves the un-emitted portion of the tick for explicit resume. Adapter or durable-history failures make the runner terminal; recovery after process interruption is deferred to persisted run state.
- The runner remains single-target per instance and may register with the global SafetyCoordinator. When an EventHistoryRepository is injected, every successfully emitted event is immediately appended to durable SQLite history. If persistence fails after the in-memory simulator accepts an event, the runner becomes terminal and the database may be missing that final event; transactional recovery/outbox handling is deferred.

## Local simulator adapter
- `TargetAdapter` is a domain-level protocol. Orchestration code must not depend on `LocalSimulatorAdapter` directly.
- Every local simulator receives a unique opaque target ID and instance ID. Its environment fingerprint is a SHA-256 digest of the simulator configuration, so equivalent configurations share a fingerprint while configuration changes produce a different value. No host secrets or platform credentials are collected.
- The initial state is READY. Starting is explicit; STOPPED is terminal for that instance.
- `ChatEvent` is immutable, timezone-aware, bound to one target, and always has `simulated=True`.
- The adapter accepts events only while RUNNING, only for its own target ID, and in strictly increasing (event_number, event_index) order.
- Stopping prevents further events but preserves the in-memory event history for inspection.
- The adapter retains an in-memory event snapshot for the live session. Durable history is written through EventHistoryRepository, keyed by target ID, and survives target removal and application restart.

## Target adapter contract
The V1 adapter is the built-in simulator. It exposes an immutable events snapshot plus identify(), verify(expected_identity), start(), emit_simulated_event(event), current_state(), and stop(). EventHistoryRepository persists emitted events and returns each target's history ordered by event number and index. No generic public-web posting adapter is part of this product.

## Safety state machine
- Each target receives its own GUI-independent safety state machine. It must be prepared with a verified target before entering READY, then explicitly started before events can be authorized.
- Every event is authorized against target availability, captured identity, environment match, adapter health, and the configured event limit immediately before emission. Unknown values fail closed.
- A pause can be resumed only by an explicit resume call after all checks pass. Event-limit pauses cannot be resumed within the same run. ERROR is terminal; stop and create a new run to recover.
- A successful event is counted only after the caller confirms emission. Reaching the configured limit pauses before the next event.

## Emergency stop coordination
- `SafetyCoordinator` registers each READY local adapter with its matching per-target safety machine.
- Emergency stop latches globally, stops every registered adapter, and stops every safety machine even if an individual adapter stop fails.
- The latch can be reset only after every registered adapter and safety machine reports STOPPED. New registrations are rejected while latched.
- A target can be unregistered only after both its adapter and safety machine are stopped.

## Safety invariants
- No event is emitted unless target verification succeeds immediately beforehand.
- Unknown or mismatched identity fails closed.
- PAUSED and STOPPED states cannot emit events.
- Emergency stop takes precedence over queued work.
- Each target has an independent state machine.
- Environment/session identity changes pause that target.

## Desktop application composition and UI
- `ApplicationServices` is the composition root for the local SQLite database, repositories, target manager, event history, and safety coordinator. Startup performs no background work.
- `MainWindow` owns target creation/removal, scenario selection, simulation controls, and persisted event history. `LibraryPage` manages categories, messages, and TXT/CSV import/export. `ScenarioPage` manages scenario CRUD, ordered category bindings, and selection policy. Library and scenario mutations are locked while a simulation worker is active. Each active target runs in its own `QThread` through `SimulationWorker`; UI commands are queued to that worker.
- The application database lives in the current user's local application-data directory; tests inject a temporary directory. The worker uses a Qt timer rather than a blocking sleep loop, and the GUI never runs scenario ticks synchronously.

## Concurrency
Use one Qt worker per active local simulator target. Route pause/resume/stop commands through queued signals, use a Qt timer rather than blocking sleeps, and let the emergency-stop coordinator stop adapters synchronously. Avoid a distributed scheduler or background service in V1.

## Testing
Unit-test normalization, import parsing, deduplication, scenario category selection, milestone scheduling, migration compatibility, repeated one-time milestone claims, and safety transitions. Integration-test temporary SQLite databases and the local simulator adapter. Keep business rules GUI-independent.
