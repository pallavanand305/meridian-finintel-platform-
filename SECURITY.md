# Security policy

## Reporting a vulnerability

**Please do not open a public GitHub issue for security vulnerabilities.**

Report vulnerabilities privately using GitHub Security Advisories:

> **[Report a vulnerability](../../security/advisories/new)**

Include reproduction steps, impact, affected versions, and any suggested remediation.
We aim to acknowledge within 2 business days and provide a remediation plan within 10.

For PGP-encrypted reports or questions about scope, contact the maintainers via the
GitHub Security Advisory channel above.

## Scope

All services, libraries, infrastructure-as-code, CI workflows, ML pipelines, and
prompt templates in this repository. See `docs/security/threat-model.md` for the
full threat model and control mapping.

## Supported versions

| Version | Supported |
|---------|-----------|
| `main`  | ✅ Yes     |
| < 0.1.0 | ❌ No      |

## Handling secrets

Never commit secrets. Use environment variables or Secrets Manager / External Secrets.
`gitleaks` runs in pre-commit and CI on every push. Rotate any exposed credential
immediately and revoke affected tokens/API keys. See
`docs/runbooks/credential-rotation.md` for the step-by-step rotation procedure.

## Disclosure policy

We follow [responsible disclosure](https://en.wikipedia.org/wiki/Responsible_disclosure).
Once a fix is merged we will publish a GitHub Security Advisory. We will credit
reporters unless they prefer to remain anonymous.
