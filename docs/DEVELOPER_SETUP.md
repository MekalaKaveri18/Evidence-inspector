# Developer Setup Guide

## Prerequisites

- Python 3.12
- Node.js 20+
- npm

## Backend

1. Create a virtual environment inside `backend/`.
2. Install dependencies with `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` at the repo root or inside `backend/`.
4. Start the API:

```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Frontend

1. Install dependencies:

```bash
cd frontend
npm install
```

2. Set the frontend API origin:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8000
```

3. Start Next.js:

```bash
npm run dev
```

## Sample Data

Use the markdown assets in `sample_data/` directly, or generate PDFs with:

```bash
python scripts/generate_sample_pdfs.py
```

## Tests

Run backend tests from `backend/`:

```bash
pytest
```
