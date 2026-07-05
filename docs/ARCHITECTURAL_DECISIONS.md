# Architectural Decisions

This branch is structured as an internal RFC plus implementation notes for a production Evidence Validation feature.

## ADR Index

- [ADR 0001: Hybrid retrieval](adr/0001-hybrid-retrieval.md)
- [ADR 0002: Statement-level validation](adr/0002-statement-level-validation.md)
- [ADR 0003: Review queue](adr/0003-review-queue.md)
- [ADR 0004: Evidence quality](adr/0004-evidence-quality.md)

## Summary

### Why the backend is now stage-based

The validation engine is intentionally split into explicit services for:

- patent analysis
- atomic statement extraction
- hybrid retrieval
- cross-encoder re-ranking
- evidence validation
- contradiction detection
- evidence quality scoring
- review queue prioritization
- evaluation

This keeps the product explainable and lets us persist stage progress for resumable analysis instead of treating the entire workflow as one opaque model call.

### Tradeoffs made in this branch

- The cross-encoder stage is implemented behind a dedicated service boundary, but the local fallback scorer is deterministic rather than a heavyweight hosted reranker. This keeps local development reliable while preserving the production seam for a stronger model.
- The evaluation report uses silver-label heuristics derived from retrieval, reranking, contradiction, and quality signals. That is honest and useful for regression tracking, but it is not a substitute for a labeled benchmark set.
- Resumability is implemented through cached stage artifacts and retrieval cache files on disk. This keeps the branch practical without introducing a full job orchestration system in the first week.
- The review queue intentionally favors precision over recall. Some statements may remain conservative, but the resulting queue is easier for attorneys to trust.

## Future Work

The following items are intentionally documented but not implemented in this branch:

- prosecution history retrieval
- PTAB decision retrieval
- scientific literature retrieval
- standards or RFC retrieval
- counter-evidence agent
- collaborative attorney review
- enterprise authentication
- audit logging
- multi-tenant architecture
