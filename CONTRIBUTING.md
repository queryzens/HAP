# Contributing to HAP

Thank you for helping make hiring more transparent and accountable!

## Branching Workflow

- `master`: Production-ready releases.
- `develop`: Integration branch for completed features.
- `feature/*`: Create a short-lived branch from `develop` for your change and open a Pull Request into `develop`.

## Pull Request Requirements

All PRs into `develop` or `master` must pass CI:
1. **Test Cases Required**: Any PR modifying `backend/app/` or `frontend/src/` must include corresponding test updates (`backend/tests/` or `frontend/src/*.test.tsx`).
2. **Backend Checks**: `ruff check .`, `ruff format --check .`, and `pytest --cov=app --cov-fail-under=80`.
3. **Frontend Checks**: `npm run lint`, `npm run build`, and `npm test`.

## Adding a New ATS or Calendar Connector

1. Create a new adapter in `backend/app/modules/integrations/connectors/` subclassing `BaseConnector`.
2. Implement `verify_webhook()` and `parse_webhook()` using the provider's official webhook/API specification (do not invent undocumented fields).
3. Register the provider in `IntegrationProvider` (`models.py`) and `CONNECTORS` (`router.py`).
4. Add unit/integration tests in `backend/tests/`.

## Security

Please report security vulnerabilities privately following [SECURITY.md](SECURITY.md).
