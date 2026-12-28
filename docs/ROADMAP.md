# PulseFlow Roadmap

## Phase 0 — Foundation
- [x] Python package, SQLite persistence, and quality tooling
- [x] Windows-first PySide6 desktop shell

## Phase 1 — Message library
- [x] Category and message CRUD
- [x] TXT/CSV import and export
- [x] Duplicate detection and transactional imports
- [x] Fresh-install starter categories

## Phase 2 — Focused live workflow
- [x] Random category message selector
- [x] No-immediate-repeat selection where alternatives exist
- [x] Session controller with a configurable message cap
- [x] Explicit Windows target capture
- [x] Captured-window verification before sending
- [x] Interval and session-limit controls
- [x] Stop control
- [x] Windows manual testing against a private test destination (user verified)
- [x] Windows packaging and clean-install verification (installer and uninstaller tested)

## Phase 3 — Controlled sequence and scheduling
- [x] Pure sequence engine for ordered category steps
- [x] Bounded consecutive repeats per step
- [x] Conditional step placement after a configured successful-send count
- [x] Advance sequence only after successful send confirmation
- [x] Pure fixed and randomized interval scheduler with a 1-second minimum
- [x] Persist named sequences and ordered steps in SQLite
- [x] Build sequence editor UI
- [x] Integrate sequence execution into Live Session
- [x] Integrate fixed/random interval scheduling into Live Session
- [x] Sequential management of multiple independently captured targets
- [x] Visual click-to-capture selection of one or more input fields
- [x] Window identity, bounds, and focus revalidation before each send
- [ ] Semantic Windows UI Automation control discovery and dynamic field revalidation (deferred; current targeting is explicit point capture)
- [x] Windows manual tests using private, authorised destinations (user verified)

## Deferred
- Incoming message/comment detection
- AI reply generation and sentiment analysis
- Platform API integrations
- Multi-account operation
- Cloud sync and account management
- Concurrent target sending

## Compatibility
Legacy scenario, milestone, and simulator database tables are retained without active application code. They are not displayed or used by the focused workflow. Keeping them avoids destructive database migrations during the refactor.

A release is complete only after automated checks, manual Windows testing, documentation, and review pass.
