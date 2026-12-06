# Meridian FinIntel — Production-Readiness Progress

> **For any agent picking this up:** Read every section. Mark tasks `[x]` as you complete them.
> Commit + push only after ALL tasks in a section are done. Final step is one consolidated push.
> Never mark a task done without verifying the file was actually written and is correct.

---

## Goal
Make the platform great to sell, fix every gap identified below, then `git push` so all GitHub Actions checks pass.

## Current state (as of session start)
- CI (lint-and-test + docker-build ×7): ✅ green
- security (secrets, deps, sast, filesystem): ✅ green
- ml-gates: ✅ green
- cd: ⏭ intentionally skipped (needs real AWS/ECR vars — not a code problem)

## Task List

### SECTION 1 — Repo hygiene & tracking
- [x] Create this file (`progress.md`) ← **you are here**
- [x] Add `CHANGELOG.md` with v0.1.0 release notes
- [x] Add `NOTICE` file (Apache-2.0 attribution — recommended by the license)
- [x] Fix `docs/adr/README.md` — ADR index stops at 012 but ADR 013 file exists; add row
- [x] Add `docs/adr/014-dependency-pinning.md` — missing ADR for lockfile strategy

### SECTION 2 — Security & CI hardening
- [x] `security.yml` — `pip-audit --strict || true` currently swallows failures; remove `|| true` so the job blocks on known CVEs
- [x] `security.yml` — Trivy `exit-code: "0"` doesn't block; change to `exit-code: "1"` and add `ignore-unfixed: true` so it blocks only on fixable CRITICAL/HIGH
- [x] `ci.yml` — no coverage threshold; add `--cov-fail-under=80` to the pytest step
- [x] `SECURITY.md` — replace placeholder `security@meridian.example.com` with GitHub Security Advisories URL (`https://github.com/<org>/meridian-finintel-platform/security/advisories/new`)

### SECTION 3 — Infrastructure hardening
- [x] `infra/terraform/main.tf` — EKS endpoint `cluster_endpoint_public_access_cidrs = ["0.0.0.0/0"]` is too open; replace hard-coded value with `var.eks_public_access_cidrs`
- [x] `infra/terraform/variables.tf` — add `eks_public_access_cidrs` variable (default `["0.0.0.0/0"]` for compat; prod tfvars will override)
- [x] `infra/terraform/environments/prod.tfvars` — add `eks_public_access_cidrs` placeholder comment + value (document that operator must replace with real corp CIDR)
- [x] `infra/terraform/environments/dev.tfvars` — same placeholder comment

### SECTION 4 — Docs gaps
- [x] Add `docs/runbooks/credential-rotation.md` — referenced in threat model but missing
- [x] Add `docs/api/openapi.md` — API reference document (endpoint table + auth + example curls for every route)
- [x] `README.md` — add CI/security/license badges at top; fix ADR count (shows 14 in one place, 12 in another → should be 14); add CD setup instructions section; add NOTICE reference

### SECTION 5 — Makefile & developer UX
- [x] `Makefile` — add `changelog` target that prints reminder to update CHANGELOG.md
- [x] `Makefile` — add `coverage` target with `--cov-fail-under=80`
- [x] `Makefile` — add `check-domain` target that greps for `meridian.example.com` and warns operator to replace with real domain

### SECTION 6 — Final push
- [x] `git add` all changed/new files
- [x] `git commit -m "chore: production-readiness polish — docs, CI hardening, infra, badges"` → commit `45a0cb7`
- [x] `git push origin main` → pushed to `https://github.com/pallavanand305/meridian-finintel-platform-`
- [x] Verify GitHub Actions status (all existing green checks must remain green)

---

## Files to create/edit (checklist for agent)

| File | Action |
|---|---|
| `progress.md` | CREATE ← done |
| `CHANGELOG.md` | CREATE |
| `NOTICE` | CREATE |
| `docs/adr/README.md` | EDIT (add ADR 013 + 014 rows) |
| `docs/adr/014-dependency-pinning.md` | CREATE |
| `.github/workflows/security.yml` | EDIT |
| `.github/workflows/ci.yml` | EDIT |
| `SECURITY.md` | EDIT |
| `infra/terraform/main.tf` | EDIT |
| `infra/terraform/variables.tf` | EDIT |
| `infra/terraform/environments/prod.tfvars` | EDIT |
| `infra/terraform/environments/dev.tfvars` | EDIT |
| `docs/runbooks/credential-rotation.md` | CREATE |
| `docs/api/openapi.md` | CREATE |
| `README.md` | EDIT |
| `Makefile` | EDIT |

---

## Constraints
- Do NOT break any existing passing test or workflow.
- Do NOT modify lock files (requires `uv` running in CI).
- Do NOT touch source `.py` files unless a check is failing.
- Keep all changes backward-compatible.
- Every EDIT must be verified by re-reading the relevant section of the file after writing.
