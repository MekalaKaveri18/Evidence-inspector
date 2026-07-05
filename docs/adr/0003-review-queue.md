# ADR 0003: Review Queue

## Status

Accepted

## Context

The review queue is the main attorney workflow. If every sentence is presented as equally important, the product becomes another manual scavenger hunt instead of a targeted audit tool.

## Decision

Rank review items by risk rather than by generation order.

The queue prioritizes:

- conflicting evidence
- unsupported statements
- weak evidence
- low source diversity

Each item includes a concise explanation of why attorney attention is required.

## Consequences

- Attorneys can start with the riskiest statements first.
- The queue exposes product trust signals more clearly than a generic “confidence” indicator.
- Engineers can inspect queue quality through the evaluation report and debug traces.

## Tradeoffs

- Some supported statements still appear in the queue when evidence diversity is low.
- Risk ranking requires more heuristics than a simple status filter, but it produces a more defensible workflow.
