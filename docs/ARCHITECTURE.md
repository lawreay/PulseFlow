# PulseFlow Architecture

## Overview
PulseFlow is a local-first Windows desktop application with two user-facing areas:
- Live Session: choose a category, capture a desktop input, configure a delay and message cap, then send random messages.
- Message Library: manage categories and messages, including TXT/CSV import and export.

## Layers
- UI: PySide6 main window and reusable library page. QTimer schedules session ticks on the GUI thread.
- Application services: a small composition root creates the SQLite database, category repository, and import/export service.
- Session service: LiveSessionController loads the selected category's messages, delegates random choice, and invokes an injected send callback.
- Selection service: RandomMessageSelector uses a secure random source by default and avoids immediate repeats when alternatives exist.
- Desktop adapter: WindowsDesktopInput captures one global left click while the app is minimised. It records the click coordinates and foreground window handle/title. Sending clicks that point and verifies the expected top-level window has focus before pasting and pressing Enter.
- Persistence: SQLite stores categories and messages under the per-user application data directory.

## Safety and failure handling
- Target capture is explicit, times out after 20 seconds, and no global input listener runs outside capture mode.
- The listener stops after one click or when capture is cancelled.
- Sending requires the captured window to still exist.
- The captured window handle, title, and bounds are checked before sending. The target is clicked and focus is checked before clipboard paste and Enter.
- Point-based capture cannot detect page-level scrolling or dynamic layout changes; users must recapture after those changes.
- A target mismatch or automation exception stops the timer and session.
- Sessions are capped at 30 messages and cannot run faster than one message every 10 seconds.
- The user can stop a session at any time.
- The app does not store platform credentials, cookies, or tokens.

## Data compatibility
Fresh installations create only the current category, message, and app-settings tables. Older installations may already contain scenario, milestone, and simulator tables; upgrades preserve those tables and their data but the current application no longer imports or uses them. Historical migrations remain available for upgrades from older schema versions.

## Testing
Pure selection and session behaviour is tested without desktop automation. Windows target capture and real input submission require manual verification on Windows against a private test destination.
