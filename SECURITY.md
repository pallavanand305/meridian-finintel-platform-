# Security policy

Report vulnerabilities privately to security@meridian.example.com (placeholder; replace
with the monitored address before launch). Do not open public issues for vulnerabilities.
Include reproduction steps, impact, and affected versions. We aim to acknowledge within
2 business days and provide a remediation plan within 10.

## Scope
All services, libraries, infrastructure-as-code, CI workflows, and prompts in this
repository. See `docs/security/threat-model.md`.

## Handling secrets
Never commit secrets. Use environment variables or Secrets Manager/External Secrets.
`gitleaks` runs in pre-commit and CI. Rotate any exposed credential immediately and
revoke affected tokens/API keys.
