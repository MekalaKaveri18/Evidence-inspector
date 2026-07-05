# API Documentation

Base URL: `http://localhost:8000`

## `POST /upload`

Upload the patent source file and the product evidence file.

Multipart form fields:

- `patent_file`
- `product_file`

Returns:

- `bundle_id`
- `status`
- `documents`

## `POST /analyze`

Queue evidence validation for an uploaded bundle.

Request body:

```json
{
  "bundle_id": "string",
  "force_reanalyze": false,
  "use_mock": true
}
```

Returns a queued status and the target bundle ID.

## `GET /report/{id}`

Returns the attorney-facing report payload, including:

- analysis paragraphs
- uploaded documents
- statement-level validation results
- evidence quality labels and measurable factors
- supporting and contradicting evidence
- prioritized review queue
- evaluation report
- pipeline progress snapshot

## `GET /report/{id}/review-queue`

Returns only the prioritized review queue items.

## `GET /report/{id}/validation`

Returns the statement-level validation objects and evidence links.

## `GET /report/{id}/metrics`

Returns attorney-facing metrics:

- average evidence coverage
- supported statements
- weak statements
- unsupported statements
- conflicting statements
- high-risk review items
- low-source-diversity statements
- evidence quality breakdown

## `GET /report/{id}/progress`

Returns the current pipeline stage snapshot:

- `current_stage`
- `percent_complete`
- stage-by-stage status and item counts

## `GET /report/{id}/evaluation`

Returns the intrinsic evaluation report generated after each analysis:

- evidence precision
- evidence recall
- unsupported detection accuracy
- false positive rate
- average evidence coverage
- review queue accuracy
- average validation latency
- label basis

## `GET /report/{id}/events`

Streams progress updates as server-sent events.

Each event includes:

- `bundle_id`
- `status`
- `updated_at`
- `progress`

## `GET /debug/{id}`

Returns engineering-oriented validation traces:

- modes
- timings
- progress
- claim matches
- validation traces
- review queue snapshot
- evaluation summary
- analysis metadata

## `GET /report/{id}/export`

Generates and streams a PDF export of the current report.

## `GET /documents/{document_id}/file`

Streams the originally uploaded patent or product document back to the client.
