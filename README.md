# Evidence Validation

Evidence Validation is a production-minded workflow for validating AI-generated patent analysis statements against uploaded evidence before attorney review.

It is intentionally built as a product feature, not a generic RAG chatbot.

## What it does

- uploads a patent source and a product evidence document
- parses PDF, markdown, or text files while preserving page numbers
- generates a draft patent analysis
- extracts atomic statements from that draft
- retrieves evidence through a hybrid pipeline:
  BM25 keyword retrieval, dense vector retrieval, reciprocal rank fusion, and cross-encoder-style re-ranking
- validates each statement with a separate contradiction search
- scores supporting passages with measurable Evidence Quality labels:
  `Strong`, `Moderate`, `Weak`, `Unsupported`
- produces a risk-ranked attorney review queue
- streams multi-stage progress updates while the analysis runs
- generates an intrinsic evaluation report after every analysis
- exposes a separate `/debug` route for engineering traces

## Pipeline

```text
Patent Analysis
  -> Atomic Statement Extraction
  -> Hybrid Retrieval
  -> Cross Encoder Re-ranking
  -> Evidence Validation
  -> Contradiction Detection
  -> Evidence Quality Scoring
  -> Review Queue
  -> Evaluation Report
```

## Repo layout

```text
backend/
  app/
  tests/
frontend/
  app/
  components/
  hooks/
  lib/
  types/
docs/
  adr/
sample_data/
scripts/
```

## Quick start

### Option 1: local development

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload
```

In a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`.

### Option 2: Docker Compose

```bash
docker compose up --build
```

## Environment

Copy `.env.example` and set:

- `OPENAI_API_KEY` for OpenAI-generated patent analysis and real embeddings
- `NEXT_PUBLIC_API_URL` for the frontend API target
- `ALLOW_MOCK_ANALYSIS=true` to keep the app usable without credentials

## Sample files

Demo source files live in `sample_data/`:

- `sample_patent.md`
- `sample_product_documentation.md`

Generate PDFs if needed:

```bash
python scripts/generate_sample_pdfs.py
```

## Documentation

- [API documentation](docs/API.md)
- [Architectural decisions index](docs/ARCHITECTURAL_DECISIONS.md)
- [Architecture diagram](docs/architecture-diagram.md)
- [Sequence diagram](docs/sequence-diagram.md)
- [ADR 0001: Hybrid retrieval](docs/adr/0001-hybrid-retrieval.md)
- [ADR 0002: Statement-level validation](docs/adr/0002-statement-level-validation.md)
- [ADR 0003: Review queue](docs/adr/0003-review-queue.md)
- [ADR 0004: Evidence quality](docs/adr/0004-evidence-quality.md)

## Future Work

The current branch deliberately does not implement the following roadmap items yet:

- prosecution history retrieval
- PTAB decision retrieval
- scientific literature retrieval
- standards or RFC retrieval
- counter-evidence agent
- collaborative attorney review
- enterprise authentication
- audit logging
- multi-tenant architecture
