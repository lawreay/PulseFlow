# Development Guide

## Principles
- Keep changes small and reviewable.
- Prefer explicit, maintainable code over clever abstractions.
- Keep business logic independent of the UI.
- Add tests with every behaviour change.
- Update product and architecture documentation when scope or behaviour changes.
- Never commit secrets, local databases, virtual environments, or build artifacts.

## Branch naming
Use one branch per isolated change:
- feature/message-library
- feature/live-session
- fix/short-description

## Local checks
    ruff check .
    ruff format --check .
    pytest

## Windows manual checks
- Verify target capture against a private test destination.
- Confirm the target window is focused before sending.
- Verify the minimum delay, session limit, and Stop control.
- Test Unicode and emoji message pasting.

## Pull requests
Include purpose and scope, implementation decisions, automated test results, manual test steps, and documentation updates. Do not merge until CI passes and the behaviour has been reviewed.
