# ADR-006: Provider-agnostic LLM interface with deterministic stub

## Context
Providers change; tests must be hermetic, fast and free.

## Decision
Define a narrow LLM protocol (prompt -> answer with citations) with adapters selected by
configuration. Ship a `StubLLM` that extracts evidence sentences and cites them, used in
tests and offline evaluation. Prompt injection screening and citation validation live in
our code, not in the provider.

## Consequences
- Tests run without network/keys and are deterministic.
- Provider swaps do not change trust logic.
- A stub can mask prompt-quality issues; real-provider evals and human review are
  required before launch.

## Alternatives
Hard-coding a provider (lock-in), recording/replaying real calls (brittle, costly).
