# PulseFlow Architecture

## Overview
PulseFlow is a local-first Windows desktop application with three user-facing workspaces:
- Live Session: choose a random category or saved sequence, capture a desktop input, configure bounded timing and message limits, then send messages.
- Message Library: manage categories and messages, including TXT/CSV import and export.
- Sequences: create named sequences and edit ordered category steps, repeats, and conditional insertion thresholds.

## Layers
- UI: PySide6 main window, reusable library page, and sequence editor page. QTimer schedules session ticks on the GUI thread.
- Application services: a composition root creates the SQLite database, category repository, sequence repository, and import/export service.
- Session service: LiveSessionController loads messages from the selected category or the next eligible category in a saved sequence, delegates random choice, and invokes an injected send callback. Sequence progress is committed only after the desktop send callback succeeds.
- Selection service: RandomMessageSelector uses a secure random source by default and avoids immediate repeats when alternatives exist.
- Sequence service: SequenceEngine advances through ordered category steps, supports bounded consecutive repeats, and defers conditional steps until their successful-send threshold is reached without blocking later regular steps. A due conditional step is inserted at its configured position before the next send. It advances only after the caller confirms a successful send. The engine is pure Python and has no UI, database, or desktop-automation dependency.
- Scheduling service: IntervalScheduler returns a fixed delay or a uniformly random delay within inclusive bounds of 1 to 120 seconds. The Live Session UI uses a single-shot QTimer and requests a fresh delay after each successful send. An active-session overlay can switch the remaining session to a fixed user-selected delay without background scheduling.
- Desktop adapter: WindowsDesktopInput captures each target with a separate deliberate left click while the app is minimised. Every target records click coordinates plus the foreground external-process window handle, process ID, title, bounds, and—when the application exposes it—a Windows UI Automation control identity. The live-session sender rotates through captured targets in capture order, one send at a time. Before interaction, the adapter restores the target if minimised, retries foreground activation, verifies the window handle and process identity, and maps the saved point proportionally within the current client-area bounds. It verifies the target again before pasting and pressing Enter.
- Persistence: SQLite stores categories, messages, named sequences, and ordered sequence steps under the per-user application data directory. The sequence editor persists changes immediately. Live Session supports category and saved-sequence sources. Fixed and randomized interval scheduling are integrated into Live Session; a fresh randomized delay is requested after each successful send.

## Safety and failure handling
- Target capture is explicit, times out after 20 seconds, and no global input listener runs outside capture mode. Multiple targets are captured one at a time and are used in sequential round-robin order.
- The listener stops after one click or when capture is cancelled.
- Sending requires the captured window to still exist.
- The captured window handle and process ID are checked before sending; the window title is display metadata and may change safely. A maximised target is not unmaximised; a minimised target is restored. The target is raised above PulseFlow with bounded activation retries and verified as foreground before the remapped point is clicked, then verified again before clipboard paste and Enter. Activation or geometry failure aborts without pasting. Runtime and validation errors stop the active session and play the system alert sound.
- Point-based visual capture cannot detect page-level scrolling or dynamic layout changes; users must recapture after those changes. Semantic Windows UI Automation control discovery is deferred. Current targeting is point-based; it does not claim semantic identification of the destination text field.
- A target mismatch or automation exception stops the timer and session.
- Sessions and sequence plans are capped at 30 sends. Fixed and randomized delays cannot be configured below 1 second or above 120 seconds. While active, the main window is minimised and a non-focus-stealing topmost overlay remains available for progress and emergency stop; it hides only during the automated click so it cannot obstruct a captured target.
- The user can stop a session at any time.
- The app does not store platform credentials, cookies, or tokens.

## Data compatibility
Fresh installations create the current category, message, app-settings, sequence, and sequence-step tables. Older installations may already contain scenario, milestone, and simulator tables; upgrades preserve those tables and their data but the current application no longer imports or uses them. Historical migrations remain available for upgrades from older schema versions.

## Testing
Pure selection, sequence, interval, and session behaviour plus sequence editor persistence are tested without desktop automation. Windows target capture and real input submission require manual verification on Windows against a private test destination.
