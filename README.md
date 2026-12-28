# PulseFlow

**Version 1.0.0 · First release**

PulseFlow is developed by Lawrence Phuka Chikapa in Malawi. Learn more at [lawreay.github.io/portfolio](https://lawreay.github.io/portfolio/) or visit [GitHub](https://github.com/lawreay).

PulseFlow is a Windows 10/11 desktop tool for sending reusable messages from a local category or saved sequence into desktop text inputs explicitly selected by the user.

## Core workflow
1. Create message categories and add reusable messages.
2. Import or export category messages as UTF-8 TXT or CSV.
3. Optionally build a saved sequence from ordered categories, repeats, and conditional insertion steps.
4. Open apps or browser pages where you are authorised to post.
5. Capture one or more target inputs by clicking each while PulseFlow is minimised.
6. Choose a random category or saved sequence, a fixed or randomized delay, and a per-session message limit.
7. Start the session. PulseFlow sends one message at a time, rotating through captured targets in capture order.
8. Stop the session at any time.

## Built-in safeguards
- Minimum interval: 1 second.
- Maximum interval: 120 seconds.
- Random range chooses a fresh delay after each successful send.
- Maximum session size: 30 messages.
- No immediate repeat when the selected category has alternatives.
- Sequence progress advances only after a successful desktop send.
- Multiple targets are processed sequentially, never concurrently.
- PulseFlow raises captured target windows above its own window, restores minimised targets, and recalculates captured click positions within the target client area after a window moves or resizes. Page-level scrolling or layout changes still require recapture.
- Runtime errors trigger an audible system alert and stop the active session.
- Target handle and title are verified before and after the click; current window bounds remap the saved point after movement or resizing. A failed target check stops the session before paste or submit.
- No account passwords, cookies, tokens, or platform credentials are stored.
- No background startup, hidden service, inbound comment reading, or cloud telemetry.

Use only on accounts and destinations you own or are authorised to operate. Respect each platform's rules and avoid repetitive or unsolicited posting. Desktop UI automation can be affected by browser layout changes, focus, permissions, and platform updates.

## Privacy
PulseFlow does not collect or transmit personal information or usage telemetry to the developer or to PulseFlow servers. The message library, settings, captured target details, and diagnostic logs remain stored locally on the user's device. Messages are entered into the desktop destination only when the user starts a session.

See [Privacy & Data Handling](docs/PRIVACY.md) and [Terms of Use](docs/TERMS.txt).

## Installation
The Windows installer displays the Terms of Use before installation. The user must explicitly accept the terms to continue; declining or cancelling exits setup without installing PulseFlow.

## Technology
- Python 3.11+
- PySide6 desktop UI
- SQLite local message library and sequence storage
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
- Privacy & policy: docs/PRIVACY.md

## Data compatibility
Fresh installations create the current library, app-settings, sequence, and sequence-step tables. Existing PulseFlow databases are upgraded in place; legacy scenario, milestone, and simulator tables are left untouched so the refactor does not destroy previously stored data. The current application no longer exposes or uses those legacy features.
