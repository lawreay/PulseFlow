# PulseFlow

PulseFlow is a Windows-first desktop application for managing reusable message libraries and running controlled chat simulations in software environments owned or operated by the user.

> Development status: Phase 0 — foundation and product boundaries.

## Version 1 scope
- Manage message categories and entries.
- Import TXT/CSV lines, normalize them, and skip duplicates.
- Configure simulation scenarios and event-count milestones.
- Manage multiple independent targets in controlled test environments.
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
Phase 0 establishes scope, package structure, quality checks, and a runnable desktop shell. Feature work will be delivered in small, independently reviewable branches.
