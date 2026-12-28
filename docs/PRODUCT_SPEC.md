# PulseFlow Product Specification

## 1. Purpose
PulseFlow is a Windows desktop application that sends reusable messages from a local category or saved category sequence into desktop text inputs explicitly selected by the user.

## 2. Primary workflow
1. Maintain categories and reusable messages.
2. Optionally create named sequences with ordered category steps, repeat counts, and conditional insertion thresholds.
3. Open an authorised target application and navigate to its comment or message input.
4. Add one or more target inputs by capturing each with a separate click while PulseFlow is minimised.
5. Choose a random category or saved sequence, an interval mode, and a session message limit.
6. Start. PulseFlow sends one message at a time, rotating through captured targets in capture order.
7. Stop manually or let the configured sequence or session limit end the run.

## 3. Functional requirements

### FR-01 Categories and messages
- Create, rename, clean, and delete categories.
- Add, edit, and delete messages.
- Preserve punctuation, casing, Unicode, and emoji.
- Reject blank entries and duplicates within a category.
- Allow the same message in different categories.
- Seed five useful starter categories on a genuinely fresh installation only.

### FR-02 Import and export
- Support UTF-8 TXT and CSV.
- TXT contains one message per non-empty line.
- CSV requires a single column or an explicit message/text column.
- Skip duplicates and report import counts.
- Import transactionally.

### FR-03 Live session sources
- Support random message selection from one selected category.
- Support saved sequences containing ordered category steps.
- Support bounded consecutive repeats per step.
- Support conditional insertion after a configured number of successful sends without blocking later regular steps.
- Advance sequence progress only after the desktop send callback succeeds.
- Avoid immediate repeats when the selected category has alternatives.
- Refresh the candidate message list on each send.
- Configure a maximum of 1 to 30 messages per session.
- Stop automatically at the session limit, sequence completion, or immediately on user request.

### FR-04 Scheduling
- Support a fixed interval or a uniformly randomized interval range.
- Enforce minimum and maximum delays between 1 and 120 seconds.
- Minimise the main window during an active session and show an always-on-top status popup with progress, the most recently sent message, target-window position, transparency, a live speed control, and an emergency stop. The popup can collapse to a small stop-enabled bubble.
- Choose a fresh randomized delay after each successful send.
- Never run concurrent send timers or concurrent target automation.

### FR-05 Desktop targets
- Capture one or more target input points while PulseFlow is minimised; cancel each capture after 20 seconds if no click is received.
- Record each click coordinate and owning top-level Windows window.
- Use targets in capture order, rotating one message at a time.
- Reject duplicate captures of the exact same window/input point.
- Before sending, verify the captured external window still exists and matches its recorded process; restore it if minimised, retry raising it above PulseFlow, and verify it is foreground before interacting. A changed window title alone must not invalidate the target.
- Where available, capture and recheck the input's Windows UI Automation identity. This is semantic validation only until an application-specific submit action is available; generic desktop automation must not guess how to post or send a message in the background.
- Recalculate the captured point from its relative position in the original window bounds when the window moves or resizes. Reject invalid geometry or points outside the supported primary monitor.
- Activate the expected window before clicking and verify focus again before pasting and submitting.
- If any target verification fails, stop the session without silently skipping to another target.
- If the page scrolls, zooms, or changes layout independently of the window geometry, the user must stop and capture the input again; point-based targeting cannot identify a semantic text field.
- Show an audible system alert whenever a runtime or validation error is presented.
- Target capture must be explicit and visible.

## 4. Non-functional requirements
- Windows 10/11.
- Local-first SQLite storage.
- No account credential, cookie, or token storage.
- No background startup, cloud sync, telemetry, or inbound comment reading.
- A visible stop control remains available while a session runs.
- Unit tests cover random selection, sequences, intervals, limits, stop behaviour, target rotation, and library persistence.

## 5. Out of scope
- Incoming comment or message detection.
- AI-generated replies or sentiment analysis.
- Scenario and milestone engines.
- Concurrent target sending.
- Platform API integrations, account management, CAPTCHA handling, proxy rotation, or anti-detection.
- Unrestricted or unattended bulk posting.

## 6. Acceptance criteria
1. Fresh installation contains starter categories; existing libraries remain unchanged.
2. Users can manage categories and messages and import/export TXT/CSV.
3. Users can save and edit category sequences.
4. A live session can run from one category or a saved sequence.
5. Fixed and randomized interval bounds are enforced.
6. The session rotates through captured targets sequentially and verifies each target before every send.
7. Stop halts future sends immediately.
8. Existing database content is preserved during upgrade.
