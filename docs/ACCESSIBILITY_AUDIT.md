# PulseFlow Accessibility Review

## Scope

This review covers the current PySide6 desktop shell: Live Session and Message Library. The former simulator, scenario, and milestone workspaces have been removed from the application.

## Implemented checks

- Accessible names are provided for the category selector, target capture, start/stop controls, delay and session-limit inputs, session status, and sent-message count.
- Form labels are associated with their input controls through QLabel buddy relationships.
- The Message Library retains accessible names for category and message lists and their actions.
- Keyboard focus styling is present for interactive controls and tab navigation.
- Automated Qt tests verify the live-session controls' accessible names and the presence of focus styling.

## Manual verification still required

Automated tests cannot prove screen-reader behaviour or Windows accessibility settings. Verify on Windows:

1. Keyboard-only navigation through Live Session and Message Library, including Tab, Shift+Tab, arrows, Enter, Space, and Escape.
2. NVDA or Windows Narrator announcements for labels, button names, list selection, enabled/disabled state, and changing session status.
3. Windows text scaling at 200%, checking dialogs, category lists, and action controls for clipping.
4. Windows High Contrast mode, checking focus, selected items, disabled controls, and destructive actions.

These checks remain outstanding until manually tested on Windows.
