# PulseFlow

**Version 1.0.0 · First release**

**Automate prepared comments and messages from your Windows desktop.**

PulseFlow is a Windows 10/11 desktop application for organising reusable comments and messages, then sending them into text input fields that you explicitly select in applications you are authorised to use. It is designed for controlled workflows such as posting prepared comments during a TikTok LIVE or entering messages into Facebook conversations. The destination application remains under your control.

PulseFlow does not read incoming comments or messages, generate automatic replies, or decide what to say. You prepare the content and choose the destination fields; PulseFlow handles the configured sequence and timing.

## What you can do

- **Organise reusable content:** Create categories, maintain message libraries, and import or export messages as UTF-8 TXT or CSV.
- **Build message sequences:** Arrange categories in a named sequence, repeat steps, and insert conditional steps after a configured number of successful sends.
- **Select destination fields:** Capture one or more visible desktop input fields yourself. PulseFlow rotates through captured targets in capture order.
- **Control sending:** Choose a category or sequence, set fixed or randomized intervals, and apply a per-session message limit.
- **Stay in control:** Monitor the active session, stop at any time, and receive an audible alert when a runtime or target-validation error stops the session.

## Quick workflow

1. Create categories and add the comments or messages you want to use.
2. Optionally create a reusable sequence from those categories.
3. Open the application or browser page where you are authorised to post or message.
4. Capture each destination input field by clicking it while PulseFlow is minimised.
5. Choose your message source, interval settings, and session limit.
6. Start the session. PulseFlow enters one prepared message at a time into the selected targets.
7. Stop the session whenever needed.

## Controls and safeguards

- Fixed or randomized intervals, bounded from 1 to 120 seconds.
- Session limit configurable from 1 to 30 messages.
- No immediate repeat when the selected category has alternatives.
- Sequence progress advances only after a successful desktop send.
- Multiple targets are processed sequentially, never concurrently.
- Captured window identity and geometry are checked before interaction. Minimized windows can be restored; moved or resized windows are re-evaluated.
- Page scrolling, browser zoom, or page-layout changes can move an input independently of its window. Stop and recapture the input after those changes.
- A failed target check or runtime error stops the session and triggers an audible system alert.
- A visible emergency stop remains available during a session.

Desktop automation depends on the destination application's current layout, focus, permissions, and platform updates. Always verify the selected destination before starting a session.

## Responsible use

Use PulseFlow only with accounts and destinations you own or are authorised to operate. Follow the rules of each platform, respect recipients, and avoid unsolicited or repetitive posting. PulseFlow is a desktop input tool, not a method for bypassing platform restrictions.

## Privacy

PulseFlow is local-first. It does not collect or transmit personal information or usage telemetry to the developer or to PulseFlow servers. The message library, settings, captured target details, and diagnostic logs remain on the user's device. Messages are entered into a selected destination only when the user starts a session.

See [Privacy & Data Handling](docs/PRIVACY.md) and [Terms of Use](docs/TERMS.txt).

## Installation

The Windows installer presents the Terms of Use. Users must accept the terms to continue; declining or cancelling exits setup without installing PulseFlow.

## About the developer

PulseFlow is developed by **Lawrence Phuka Chikapa**, an IT professional and software developer based in Malawi.

- Portfolio: [lawreay.github.io/portfolio](https://lawreay.github.io/portfolio/)
- GitHub: [github.com/lawreay](https://github.com/lawreay)

## Technology

- Python 3.11+
- PySide6 desktop UI
- SQLite local message library and sequence storage
- Windows desktop input automation
- pytest and Ruff

## Development setup (Windows PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest
python -m pulseflow
```

## Project documents

- [Product specification](docs/PRODUCT_SPEC.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Accessibility audit](docs/ACCESSIBILITY_AUDIT.md)
- [Development guide](CONTRIBUTING.md)
- [Privacy & policy](docs/PRIVACY.md)

## Data compatibility

Fresh installations create the current library, app-settings, sequence, and sequence-step tables. Existing PulseFlow databases are upgraded in place; legacy scenario, milestone, and simulator tables are left untouched so the refactor does not destroy previously stored data. The current application no longer exposes or uses those legacy features.
