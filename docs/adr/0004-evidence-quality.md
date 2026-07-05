# ADR 0004: Evidence Quality

## Status

Accepted

## Context

Attorneys should not be asked to trust an arbitrary confidence percentage emitted by a model. The review workflow needs measurable reasons for why a passage is strong, moderate, weak, or unsupported.

## Decision

Replace confidence percentages with Evidence Quality labels derived from measurable factors:

- retrieval agreement
- reranker score
- source authority
- citation completeness
- claim coverage
- semantic support

The UI surfaces `Strong`, `Moderate`, `Weak`, and `Unsupported` rather than model confidence.

## Consequences

- The product communicates why evidence is trustworthy.
- Evaluation and debugging can reuse the same factors that attorneys see.
- The scoring system is deterministic and therefore easier to regression-test.

## Tradeoffs

- Evidence Quality is still a heuristic and should be calibrated against labeled review data over time.
- The measurable-factor approach is more work than showing a confidence number, but it is far better aligned with attorney trust and auditability.
