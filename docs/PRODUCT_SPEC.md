# PulseFlow — Product Specification

## 1. Purpose
PulseFlow is a Windows desktop tool for building and operating controlled chat simulations. It supports testing chat interfaces, message flows, reaction rendering, target handling, and pause/recovery behaviour without manufacturing activity on public platforms.

## 2. Primary user
A developer or operator testing chat-like interfaces they own or are authorized to test.

## 3. V1 functional requirements

### FR-01 — Categories
- Create, rename, clean, and delete categories.
- Trim category names and compare them case-insensitively.
- Require confirmation before deleting a category.
- Cleaning removes messages but preserves the category.

### FR-02 — Message entries
- Add, edit, and remove messages.
- Preserve intentional punctuation, casing, and emoji.
- Reject empty or whitespace-only entries.
- Prevent duplicates within a category after normalization.
- Allow the same message in different categories.

### FR-03 — Import
- Support UTF-8 TXT and CSV.
- TXT: one message per non-empty line.
- CSV: explicit message column or single-column file; reject ambiguous multi-column files.
- Trim outer whitespace and normalize Unicode consistently.
- Skip duplicates already in the category and duplicates within the import.
- Report rows read, added, duplicates skipped, blank rows, and invalid rows.
- Import transactionally; database failure must not leave partial imports.

### FR-04 — Simulation scenarios
- A scenario selects message categories and a deterministic or seeded-random selection strategy.
- Milestones trigger on simulated event counts, not public comments.
- Milestones may be one-time or repeat at a configured interval.
- Each milestone has a message, event threshold, enabled state, and priority.
- One-time milestones must never fire twice.
- Simulation output must be visibly labelled as simulated.

### FR-05 — Multiple test targets
- Support multiple independent local simulator instances.
- Each target has its own identity, scenario, state, and event log.
- A failure in one target must not silently affect another.
- V1 target adapter is the built-in local simulator, not public social platforms.

### FR-06 — Safety monitor
- States: STOPPED, READY, RUNNING, PAUSED, ERROR.
- Pause on target loss, identity mismatch, environment/session change, adapter error, or configured limit.
- Resume requires explicit user action after the condition clears.
- Emergency stop cancels pending work immediately.
- Unknown target state means no action.

## 4. Non-functional requirements
- Windows 10/11 support.
- Local-first operation; no platform credentials or cookies.
- SQLite with schema migrations, foreign keys, and transactions.
- Responsive UI.
- Business rules testable without GUI automation.
- Structured logs must not store secrets.
- No hidden background execution or automatic startup.

## 5. Out of scope
- Public-platform comment automation.
- Facebook, YouTube, TikTok, or other platform API integrations.
- Post publishing and spreadsheet-driven publishing.
- Account/session management.
- CAPTCHA handling, anti-detection, proxy rotation, or rate-limit evasion.
- Cloud synchronization and multi-user collaboration.

## 6. Acceptance criteria
1. Users can create and manage categories.
2. TXT/CSV imports deduplicate reliably and report accurate counts.
3. Milestones fire exactly at configured simulated event counts.
4. Multiple local simulator targets operate independently.
5. Target loss or environment change pauses a simulation before another event is emitted.
6. Emergency stop halts all active simulations.
7. Tests cover normal, boundary, and failure paths.
