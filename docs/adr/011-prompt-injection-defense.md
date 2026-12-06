# ADR-011: Defense-in-depth prompt-injection handling

## Context
Retrieved documents and user questions are untrusted; attackers may try to override
instructions, exfiltrate prompts/data, or smuggle delimiters.

## Decision
Screen both user input and retrieved context with pattern/heuristic detectors, sanitize
or drop hostile content, clearly delimit and label evidence, instruct the model to treat
context as data, and enforce citation validation outside the model. Do not expose system
prompts or secrets to the model. Evaluate detection with a curated corpus and gate
promotions on detection rate.

## Consequences
- Multiple independent controls reduce single-point failure.
- Heuristics have false positives/negatives; monitoring and corpus updates are needed.
- The model is never the sole enforcement point for trust.

## Alternatives
Prompt-only defenses (bypassable), blocking all instructions in documents (breaks
legitimate text).
