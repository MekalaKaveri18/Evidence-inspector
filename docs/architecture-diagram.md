# Architecture Diagram

```mermaid
flowchart LR
    A[Attorney uploads patent + product docs] --> B[FastAPI Upload API]
    B --> C[SQLite / SQLModel]
    B --> D[Local file storage]
    D --> E[Document Parser]
    E --> F[Claim Extractor + Semantic Chunker]
    F --> G[Embedding Service]
    F --> H[BM25 Retriever]
    G --> I[Dense Retriever / FAISS]
    H --> J[Reciprocal Rank Fusion]
    I --> J
    J --> K[Cross Encoder Re-ranker]
    K --> L[Patent Analysis Service]
    L --> M[Atomic Statement Extractor]
    M --> N[Statement Validation Workers]
    N --> O[Contradiction Detector]
    O --> P[Evidence Quality Scorer]
    P --> Q[Review Queue Prioritizer]
    Q --> R[Evaluation Service]
    R --> C
    C --> S[Next.js Attorney UI]
    C --> T[Progress Events Stream]
    C --> U[Debug Route]
    C --> V[PDF Export Service]
    N --> W[Retrieval Cache + Stage Artifacts]
    W --> N
```
