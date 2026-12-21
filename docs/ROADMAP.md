# PulseFlow — Roadmap

## Phase 0 — Foundation
- [x] Confirm purpose and product boundaries
- [x] Define V1 requirements and acceptance criteria
- [x] Define architecture and safety invariants
- [x] Add runnable Python package and quality tooling
- [x] Add CI workflow

## Phase 1 — Message library
- [ ] SQLite schema and migrations
- [ ] Category CRUD
- [ ] Message CRUD
- [ ] TXT and CSV import
- [ ] Duplicate detection and import report
- [ ] Export category messages
- [ ] Transaction rollback and Unicode tests

## Phase 2 — Scenario and milestone engine
- [ ] Scenario CRUD
- [ ] Category selection
- [ ] Seeded message selection
- [ ] One-time and repeating milestones
- [ ] Deterministic event counter
- [ ] Scenario tests

## Phase 3 — Local simulator and multi-target manager
- [ ] Built-in chat simulator
- [ ] Independent target instances
- [ ] Target identity and environment fingerprint
- [ ] Per-target event history
- [ ] Multi-target integration tests

## Phase 4 — Safety and desktop experience
- [ ] Safety state machine
- [ ] Target-loss and environment-change pause
- [ ] Global emergency stop
- [ ] Explicit resume confirmation
- [ ] PySide6 dashboard and target manager
- [ ] Accessibility and keyboard navigation review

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
