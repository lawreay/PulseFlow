# Development Guide

## Principles
- Keep changes small and reviewable.
- Prefer explicit, maintainable code over clever abstractions.
- Keep business logic independent of the UI.
- Add tests with every behaviour change.
- Update phase documentation when scope or behaviour changes.
- Never commit secrets, local databases, virtual environments, or build artifacts.

## Branch naming
Use one branch per phase or isolated change:
- feature/phase-1-message-library
- feature/phase-2-simulation-engine
- fix/short-description

## Local checks
    ruff check .
    ruff format --check .
    pytest

## Pull requests
Include purpose and scope, implementation decisions, tests and results, manual test steps, and documentation updates. Do not merge until CI passes and the behaviour has been reviewed.
