# ADR 0002: Statement-Level Validation

## Status

Accepted

## Context

Patent attorneys do not review an entire generated narrative as one unit. They review the specific sentences that may overstate product support, omit caveats, or conflict with the evidence record.

## Decision

Extract atomic statements from the generated patent analysis and validate each statement independently.

Each statement receives:

- supporting evidence
- contradicting evidence when present
- a final status
- attorney-facing reasoning
- measurable evidence quality factors
- a review rationale

## Consequences

- The UI can surface a precise review queue instead of a generic document-level score.
- We can parallelize validation work across large analyses.
- The export and debug views stay aligned because the statement row is the main unit of persistence.

## Tradeoffs

- Sentence extraction introduces additional pipeline work and more state to persist.
- Some nuanced multi-sentence reasoning will be split into smaller pieces, which is acceptable because the product prioritizes reviewability over literary coherence.
