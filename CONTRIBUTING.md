# Contributing

## Setup
```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev,ml]"
pre-commit install
python -m pytest
```

## Workflow
1. Branch from `main`; keep changes focused.
2. Add/update tests (unit, contract, integration, or e2e as appropriate).
3. Run `pytest`, `ruff check`, `ruff format --check`, and `mypy libs services`.
4. Update docs/ADRs when changing architecture, trust boundaries, or APIs.
5. Open a PR with a clear description, risk assessment, and rollout/rollback plan.

## Rules
- Never commit secrets or real customer data.
- Preserve tenant isolation and citation enforcement; changes there require tests and
  review from an owner.
- Model changes must pass `ml-gates` before promotion.
- Keep event schemas backward compatible; bump `schema_version` for breaking changes.
- If a secret is ever exposed, follow `docs/runbooks/credential-rotation.md` immediately.

## Releases
Run `make changelog` for a reminder, then update `CHANGELOG.md` before tagging.
Conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`, `refactor:`).
