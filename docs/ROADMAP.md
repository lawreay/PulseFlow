# PulseFlow — Roadmap

## Phase 0 — Foundation
- [x] Confirm purpose and product boundaries
- [x] Define V1 requirements and acceptance criteria
- [x] Define architecture and safety invariants
- [x] Add runnable Python package and quality tooling
- [x] Add CI workflow

## Phase 1 — Message library
- [x] SQLite schema and migrations
- [x] Category CRUD
- [x] Message CRUD
- [x] TXT and CSV import
- [x] Duplicate detection and import report
- [x] Export category messages
- [x] Transaction rollback and Unicode tests
- [ ] First-run starter categories and example messages

## Phase 2 — Scenario and milestone engine
- [x] Scenario CRUD
- [x] Ordered multi-category scenario binding
- [x] Sequential selection across combined category messages
- [x] Seeded-random selection
- [x] One-time and repeating milestones
- [x] Atomic, durable one-time milestone claims
- [x] Milestone message content, enabled state, and priority
- [x] Deterministic event counter
- [x] Scenario and migration regression tests
- [x] Final CI and review approval
- [x] Merge Phase 2

## Phase 3 — Local simulator and multi-target manager
- [x] Built-in chat simulator
  - [x] Immutable simulated chat-event model and adapter contract
  - [x] In-memory local simulator with explicit start/stop lifecycle
  - [x] Connect scenario selection and milestones to simulator events
- [x] Independent target instances
  - [x] Create, locate, list, verify, and safely remove independent local targets
- [x] Target identity and environment fingerprint
  - [x] Unique opaque simulator identity and fail-closed identity verification
  - [x] Re-verify the captured target identity before every emitted event
- [x] Per-target event history
  - [x] Persist simulated events in SQLite by target ID and event/index order
  - [x] Verify history survives database reopen and target removal
- [x] Multi-target isolation and lifecycle integration tests

## Phase 4 — Safety and desktop experience
- [x] Safety state machine
  - [x] Per-target STOPPED/READY/RUNNING/PAUSED/ERROR transitions
  - [x] Fail-closed checks for target, identity, environment, adapter health, and event limits
  - [x] Explicit resume and terminal stop/error behavior
- [x] Target-loss and environment-change pause
  - [x] Runner pauses before the next event and preserves pending tick events
  - [x] Explicit resume re-verifies target identity and environment
- [x] Global emergency stop
  - [x] Latched coordinator stops all registered adapters and safety machines
  - [x] Reset requires every registered target to be stopped
- [x] Explicit resume confirmation
  - [x] Resume is a caller action; failed checks leave the run paused
- [ ] PySide6 dashboard and target manager
  - [x] Application composition root and per-user SQLite data directory
  - [x] Target create/list/remove shell and scenario selector
  - [x] Message library category/message management and TXT/CSV import/export UI
  - [x] Simulation controls and per-target worker threads
  - [x] Live persisted event history
  - [x] Scenario milestone management UI (create, edit, enable/disable, priority, repeat interval, delete)
  - [x] Emergency-stop and reset controls
- [ ] Accessibility and keyboard navigation review
  - [x] Accessible names and label relationships for desktop controls
  - [x] Visible keyboard focus for text fields, checkboxes, lists, buttons, and tabs
  - [x] Automated accessibility regression coverage
  - [ ] Manual Windows keyboard, screen-reader, High Contrast, and 200% text-scaling verification

## Phase 5 — Release hardening
- [ ] Windows packaging
- [ ] Clean-install testing
- [ ] Database backup/export
- [ ] Logging and diagnostics
- [ ] User documentation
- [ ] Versioned release

## Deferred
- Public social-platform automation and posting.
- Platform API integrations.
- Excel-driven publishing.
- Cloud sync and account management.

A phase is complete only when acceptance criteria pass, documentation is updated, and changes are reviewed before merge.
