# ADR-014: Hashed Dependency Lockfiles for Reproducible, Tamper-Evident Builds

## Status
Accepted

## Context
Python's default `>=` version specifiers in `pyproject.toml` allow any compatible
version to install. This means two builds on different days can install different
transitive dependency versions, breaking reproducibility and making supply-chain
auditing difficult. Enterprise buyers and SOC 2 auditors expect evidence of
tamper-evident, reproducible builds.

Three options were considered:

1. **No lockfile** — fast to maintain, but non-reproducible; CI can install a
   silently updated package with a CVE before `pip-audit` flags it.
2. **Poetry / uv.lock** — single lockfile; excellent for applications, but the
   monorepo has four distinct dependency surfaces (base runtime, control-plane,
   dev/test, ML) that need different resolution sets.
3. **Multiple hashed requirement files** (`uv pip compile --generate-hashes`) —
   per-surface lockfiles with SHA-256 hashes for every wheel and sdist; standard
   `pip install -r` compatible; auditable by any tool.

## Decision
Generate and commit four hashed lockfiles:

| File | Surface |
|---|---|
| `requirements.lock` | Base runtime (all services except control-plane extras and ML) |
| `requirements-controlplane.lock` | Base + Django/DRF/gunicorn |
| `requirements-dev.lock` | Base + all test/lint/type-check tools |
| `requirements-ml.lock` | Base + PyTorch/transformers/sentence-transformers/MLflow |

Generated with:
```
uv pip compile pyproject.toml --universal --generate-hashes --python-version 3.11 -o requirements.lock
```
(see `make lock` for all four commands).

CI and all Dockerfiles install exclusively from these lock files, then install the
editable package with `--no-deps`:
```
pip install -r requirements-dev.lock
pip install --no-deps -e .
```

The `pyproject.toml` ranges (`>=`) remain as the human-maintained input; the lockfiles
are the machine-maintained build artefacts.

## Consequences
**Positive:**
- Every CI run and every Docker image uses identical byte-for-byte package versions.
- SHA-256 hashes let `pip` refuse tampered packages before they execute.
- `pip-audit` and Trivy scan exact installed versions, not specifier ranges.
- Dependabot can open PRs that regenerate the lockfiles on its schedule.

**Negative:**
- Developers must run `make lock` (requires `uv`) to update dependencies — cannot
  just edit `pyproject.toml`.
- The four lockfiles add ~2 000 lines to the repository.
- Platform-specific wheels (e.g., CUDA-enabled torch) require `--python-platform linux`
  for the ML lock (already handled in `Makefile`).

## Alternatives considered
- **Poetry** — rejected because Poetry's lock format is not natively consumed by
  Docker's standard `pip install -r`; would require a Poetry installation step in
  every image.
- **Dependabot auto-merge** — not yet enabled; will be added in a follow-up once
  the test suite demonstrates sufficient reliability for automated merges.
