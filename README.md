# PulseFlow

PulseFlow is a Windows-first desktop application for managing reusable message libraries and running controlled chat simulations in software environments owned or operated by the user.

> Development status: Phase 3 — local simulator and multi-target manager.

## Version 1 scope
- Manage message categories and entries.
- Import TXT/CSV messages, normalize them, and skip duplicates.
- Export single-line messages to TXT; use CSV when messages contain embedded line breaks.
- Configure scenarios with one or more ordered message categories.
- Select messages sequentially or with seeded randomness across the combined category sequence.
- Configure one-time and repeating event-count milestones with message content, enabled state, and priority.
- Persist one-time milestone claims so repeated lookups and application restarts cannot trigger them again.
- Simulate chat events in isolated local targets, with each event visibly and structurally marked as simulated.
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
Phase 3 begins by defining an immutable simulated chat-event model and a target-adapter contract, then implementing an in-memory local simulator with explicit lifecycle and identity checks. Scenario orchestration, independent target management, and durable event history are still in progress. The simulator has no public-platform connection or posting capability.
