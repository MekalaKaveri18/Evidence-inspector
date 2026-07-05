# Sequence Diagram

```mermaid
sequenceDiagram
    participant U as Patent Attorney
    participant F as Next.js Frontend
    participant A as FastAPI API
    participant P as Validation Pipeline
    participant R as Hybrid Retriever
    participant O as OpenAI / Mock Analysis
    participant D as SQLite + Disk

    U->>F: Upload patent + product docs
    F->>A: POST /upload
    A->>D: Persist files and bundle metadata
    A-->>F: bundle_id
    F->>A: POST /analyze
    A->>P: Queue background validation job
    P->>D: Load or persist cached stage artifacts
    P->>O: Generate draft patent analysis
    P->>P: Extract atomic statements
    loop For each statement in parallel
        P->>R: BM25 + dense retrieval
        R->>R: RRF + cross-encoder re-ranking
        P->>R: Contradiction search
        P->>P: Evidence validation + quality scoring
    end
    P->>P: Rank review queue + generate evaluation report
    P->>D: Persist statements, evidence links, metrics, debug data
    F->>A: GET /report/{id}/events
    A-->>F: Streaming progress updates
    F->>A: GET /report/{id}
    A-->>F: Analysis, review queue, quality metrics, citations
    U->>F: Click a sentence
    F-->>U: Show status, supporting passages, contradictions, and review rationale
    U->>F: Export report
    F->>A: GET /report/{id}/export
    A->>D: Render PDF to export path
    A-->>F: PDF file
```
