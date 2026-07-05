from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import JSON, Column, Text
from sqlmodel import Field, SQLModel


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ReportBundle(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    status: str = Field(default="uploaded", index=True)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    analysis_markdown: str | None = Field(default=None, sa_column=Column(Text))
    analysis_json: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    coverage_json: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    debug_json: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    export_path: str | None = None
    error_message: str | None = Field(default=None, sa_column=Column(Text))


class SourceDocument(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    bundle_id: str = Field(foreign_key="reportbundle.id", index=True)
    document_type: str = Field(index=True)
    file_name: str
    mime_type: str
    file_path: str
    page_count: int = 0
    checksum: str
    metadata_json: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utc_now)


class TextChunk(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    bundle_id: str = Field(foreign_key="reportbundle.id", index=True)
    document_id: str = Field(foreign_key="sourcedocument.id", index=True)
    chunk_index: int
    page_number_start: int
    page_number_end: int
    content: str = Field(sa_column=Column(Text))
    metadata_json: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=utc_now)


class Statement(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    bundle_id: str = Field(foreign_key="reportbundle.id", index=True)
    paragraph_index: int = Field(index=True)
    sentence_index: int
    text: str = Field(sa_column=Column(Text))
    claim_reference: str | None = None
    status: str = Field(default="Pending", index=True)
    reasoning: str | None = Field(default=None, sa_column=Column(Text))
    evidence_summary: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utc_now)


class EvidenceLink(SQLModel, table=True):
    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    statement_id: str = Field(foreign_key="statement.id", index=True)
    chunk_id: str = Field(foreign_key="textchunk.id", index=True)
    rank: int
    source_document: str
    page_number: int
    similarity_score: float
    snippet: str = Field(sa_column=Column(Text))
    assessment: str = Field(default="candidate")
    insufficiency_reason: str | None = Field(default=None, sa_column=Column(Text))
    metadata_json: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
