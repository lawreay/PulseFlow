# PulseFlow

PulseFlow is a Windows-first desktop application for managing reusable message libraries and running controlled chat simulations in software environments owned or operated by the user.

> Development status: Phase 2 — scenario and milestone engine.

## Version 1 scope
- Manage message categories and entries.
- Import TXT/CSV messages, normalize them, and skip duplicates.
- Export single-line messages to TXT; use CSV when messages contain embedded line breaks.
- Configure scenarios with one or more ordered message categories.
- Select messages sequentially or with seeded randomness across the combined category sequence.
- Configure one-time and repeating event-count milestones with message content, enabled state, and priority.
- Persist one-time milestone claims so repeated lookups and application restarts cannot trigger them again.
- Run simulations against multiple independent local targets.
- Verify target identity and pause safely on target/environment changes.
- Keep a local activity log.

## Explicit non-goals
PulseFlow V1 will not automate public social-media comments, manufacture audience engagement, impersonate viewers, or distribute repetitive messages across public accounts. Platform integrations and post publishing are out of scope. The initial target adapter is a local simulator.

## Technology
- Python 3.11+
- PySide6 desktop UI
- SQLite persistence
- pytest and Ruff

## Setup (Windows PowerShell)
    py -3.11 -m venv .venv
    .\\.venv\\Scripts\\Activate.ps1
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
Phase 2 implements persisted scenario configuration, ordered multi-category selection, deterministic sequential/seeded-random message selection, and one-time/repeating milestones. One-time milestones are claimed transactionally and only returned once. Milestones carry message content, enabled state, and priority. The engine contains no UI or external posting behaviour.
