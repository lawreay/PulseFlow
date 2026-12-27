# PulseFlow Accessibility Review

## Scope

This review covers the PySide6 desktop shell and its Message library, Scenarios, and Milestones workspaces. It focuses on WCAG 2.2 AA basics that can be verified from the UI code and automated Qt tests.

## Findings and fixes

| Area | Finding | Change |
| --- | --- | --- |
| Programmatic labels | Several controls relied on nearby visual text without a label-to-control relationship. | Added QLabel buddies for the dashboard scenario and event-limit controls, library lists, scenario category controls, and milestone scenario/rule lists. |
| Accessible names | Short actions such as Add, Rename, Clean, Delete, Move up, and New lacked enough context when announced alone. | Added explicit accessible names to context-sensitive controls and dynamic status labels. |
| Keyboard focus | The stylesheet defined focus borders for buttons, lists, combo boxes, and spin boxes, but not line edits, multi-line editors, checkboxes, or tabs. | Added a consistent visible focus border to those controls and tab headers. |
| Disabled-control contrast | Disabled text used #98a2b3 on #f2f4f7, approximately 2.34:1. | Changed disabled text to #667085 on #f2f4f7, approximately 4.51:1. |
| Target size | Main buttons are at least 34 px high and the scenario selector is 36 px high. | Existing dimensions meet the WCAG 2.2 AA 24 px minimum target-size baseline. |

## Automated regression coverage

The desktop test suite now checks:

- Accessible names on simulation actions and key workspace controls.
- Label buddy relationships for dashboard, library, scenario, and milestone controls.
- Non-NoFocus keyboard focus policies for representative controls and the tab bar.
- Presence of visible focus styling for line edits, multi-line editors, checkboxes, and tab headers.

## Manual verification still required

The source and automated tests cannot prove assistive-technology behaviour. Before marking the accessibility review fully complete, test on Windows with:

1. Keyboard only: Tab, Shift+Tab, arrow keys, Enter, Space, and Escape across all four workspaces. Confirm focus is always visible and follows the visual workflow.
2. NVDA or Windows Narrator: confirm labels, button names, list names, current selection, enabled/disabled state, and dynamic status changes are announced clearly.
3. Windows text scaling at 200%: verify that labels, dialogs, lists, and action buttons remain readable and operable without clipping or overlap.
4. High Contrast mode: verify focus, selected list items, disabled controls, and destructive actions remain distinguishable.

These manual checks are intentionally marked as outstanding; they have not been simulated or claimed as passed by this code review.
