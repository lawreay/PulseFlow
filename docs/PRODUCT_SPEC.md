# PulseFlow Product Specification

## 1. Purpose
PulseFlow is a Windows desktop application that sends randomly selected messages from a chosen local category into a desktop text input selected by the user.

## 2. Primary workflow
1. Maintain categories and reusable messages.
2. Open an authorised target application and navigate to its comment or message input.
3. Start target capture in PulseFlow, which minimises itself.
4. Click the intended input box. PulseFlow records the click point and owning top-level window.
5. Choose a category, send interval, and session message limit.
6. Start. PulseFlow selects and submits one random category message per interval.
7. Stop manually or let the configured session limit end the run.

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

### FR-03 Random session
- A session uses exactly one selected category.
- Select messages randomly from that category.
- Avoid immediate repeats when the category has alternatives.
- Refresh the candidate list on each send so library edits are reflected in the next session, not mid-session.
- Configure an interval from 10 to 120 seconds.
- Configure a maximum of 1 to 30 messages per session.
- Stop automatically at the session limit or immediately on user request.

### FR-04 Desktop target
- Capture one click while PulseFlow is minimised; cancel capture after 20 seconds if no click is received.
- Record the click coordinates and owning top-level Windows window.
- Before sending, verify the captured window still exists.
- Click the captured point and verify that the expected window has focus before pasting and submitting.
- If target verification fails, stop without sending.
- If the page scrolls, zooms, or changes layout, the user must stop and capture the input again; point-based targeting cannot identify a semantic text field.
- Target capture must be explicit and visible.

## 4. Non-functional requirements
- Windows 10/11.
- Local-first SQLite storage.
- No account credential, cookie, or token storage.
- No background startup, cloud sync, telemetry, or inbound comment reading.
- A visible stop control remains available while a session runs.
- Unit tests cover random selection, limits, empty categories, stop behaviour, and library persistence.

## 5. Out of scope
- Incoming comment or message detection.
- AI-generated replies or sentiment analysis.
- Scenario and milestone engines.
- Multiple simulator targets and simulated event history.
- Platform API integrations, account management, CAPTCHA handling, proxy rotation, or anti-detection.
- Unrestricted or unattended bulk posting.

## 6. Acceptance criteria
1. Fresh installation contains starter categories; existing libraries remain unchanged.
2. Users can manage categories and messages and import/export TXT/CSV.
3. A selected category is the only source of session messages.
4. Random selection avoids immediate repeats when alternatives exist.
5. Minimum interval and maximum session size are enforced.
6. The selected desktop window is verified before every send.
7. Stop halts future sends immediately.
8. Existing database content is preserved during upgrade.
