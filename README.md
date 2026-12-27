# PulseFlow

PulseFlow is a Windows-first desktop application for managing reusable message libraries and running controlled chat simulations in software environments owned or operated by the user.

 > Development status: Phase 5 — release hardening.

## Version 1 scope
- Start with five preconfigured message categories and example entries on a fresh install; existing libraries are preserved.
- Manage message categories and entries.
- Import TXT/CSV messages, normalize them, and skip duplicates.
- Export single-line messages to TXT; use CSV when messages contain embedded line breaks.
- Configure scenarios with one or more ordered message categories.
- Select messages sequentially or with seeded randomness across the combined category sequence.
- Configure one-time and repeating event-count milestones with message content, enabled state, and priority.
- Persist one-time milestone claims so repeated lookups and application restarts cannot trigger them again.
- Run scenario-driven simulations in isolated local targets; all emitted events are visibly and structurally marked as simulated.
- Verify target identity before each event and fail closed on identity changes.
- Keep durable, target-scoped simulated event history in SQLite.

## First-run experience
A fresh installation includes General Chat, Questions, Positive Reactions, Short Replies, and Support and Help, with five sample messages in each. The starter pack is seeded once, only when the library is empty. Existing user content is never overwritten or mixed with sample data.

## Explicit non-goals
PulseFlow V1 will not automate public social-media comments, manufacture audience engagement, impersonate viewers, or distribute repetitive messages across public accounts. Platform integrations and post publishing are out of scope. The initial target adapter is a local simulator.

## Technology
- Python 3.11+
- PySide6 desktop UI
- SQLite persistence
- pytest and Ruff

## Setup (Windows PowerShell)
    py -3.11 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -e ".[dev]"
    pytest
    python -m pulseflow

## Project documents
- Product specification: docs/PRODUCT_SPEC.md
- Architecture: docs/ARCHITECTURE.md
- Roadmap: docs/ROADMAP.md
- Development guide: CONTRIBUTING.md

## Current phase
The local simulator now consumes the existing scenario engine. Each simulation tick emits all due milestone messages in priority order, followed by the selected scenario message. Multiple chat events may share one simulated event number and are ordered by event index. Each event is verified against the captured target identity immediately before emission. Durable event history is stored per target in SQLite. The safety state machine, emergency stop, and runner safety checks are implemented. The PySide6 dashboard is being delivered in small increments. No public-platform connection or posting capability exists.
