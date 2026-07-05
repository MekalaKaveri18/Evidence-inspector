# ADR 0001: Hybrid Retrieval

## Status

Accepted

## Context

Evidence Validation must maximize precision for attorney review. Dense-only retrieval can miss exact legal or technical terms, while keyword-only retrieval is brittle when product language paraphrases the claim.

## Decision

Use a staged hybrid retrieval stack:

1. BM25 keyword retrieval
2. Dense vector retrieval
3. Reciprocal Rank Fusion
4. Cross-encoder-style re-ranking

The hybrid retriever searches the product evidence corpus, merges lexical and semantic candidates, then re-ranks a small set of passages for precision.

## Consequences

- We gain better precision than dense-only or keyword-only retrieval.
- We can explain why a passage ranked highly by showing retrieval agreement, reranker score, and claim coverage.
- We accept higher implementation complexity in exchange for a more trustworthy review surface.

## Tradeoffs

- Running multiple retrieval stages costs more latency than a single nearest-neighbor lookup.
- The local reranker fallback is deterministic and pragmatic, but a production deployment should be able to swap in a stronger model without changing the pipeline contract.
