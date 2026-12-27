# PulseFlow

PulseFlow is a Windows 10/11 desktop tool for sending randomly selected messages from a chosen category into a user-selected desktop text input.

## Core workflow
1. Create message categories and add reusable messages.
2. Import or export category messages as UTF-8 TXT or CSV.
3. Open an app or browser page where you are authorised to post.
4. Capture the target comment/message input by clicking it while PulseFlow is minimised.
5. Choose a category, delay, and per-session message limit.
6. Start the session. PulseFlow selects a random message, pastes it into the captured input, and submits it on each timer tick.
7. Stop the session at any time.

## Built-in safeguards
- Minimum interval: 10 seconds.
- Maximum interval: 120 seconds.
- Maximum session size: 30 messages.
- No immediate repeat when the selected category has alternatives.
- PulseFlow activates the captured target window before clicking. It preserves maximised windows and restores only minimised ones.
- Target handle, title, and bounds are verified before and after the click; failed activation aborts before paste or submit.
- No account passwords, cookies, tokens, or platform credentials are stored.
- No background startup, hidden service, inbound comment reading, or cloud telemetry.

Use only on accounts and destinations you own or are authorised to operate. Respect each platform's rules and avoid repetitive or unsolicited posting. Desktop UI automation can be affected by browser layout changes, focus, permissions, and platform updates.

## Technology
- Python 3.11+
- PySide6 desktop UI
- SQLite local message library
- Windows desktop input automation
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
- Accessibility audit: docs/ACCESSIBILITY_AUDIT.md
- Development guide: CONTRIBUTING.md

## Data compatibility
Fresh installations create only the current library and app-settings tables. Existing PulseFlow databases are upgraded in place; legacy scenario, milestone, and simulator tables are left untouched so this refactor does not destroy previously stored data. The new application no longer exposes or uses those features.
