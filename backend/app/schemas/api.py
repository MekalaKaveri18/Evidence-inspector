from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


ValidationStatus = Literal["Supported", "Weak Evidence", "Unsupported", "Conflicting", "Pending"]
EvidenceQualityLabel = Literal["Strong", "Moderate", "Weak", "Unsupported"]
EvidenceStance = Literal["supporting", "contradicting", "candidate"]
ReviewRisk = Literal["Critical", "High", "Medium", "Low"]


class DocumentResponse(BaseModel):
    id: str
    document_type: str
    file_name: str
    mime_type: str
    page_count: int
    download_url: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class UploadResponse(BaseModel):
    bundle_id: str
    status: str
    documents: list[DocumentResponse]


class AnalyzeRequest(BaseModel):
    bundle_id: str
    force_reanalyze: bool = False
    use_mock: bool | None = None


class AnalyzeResponse(BaseModel):
    bundle_id: str
    status: str
    message: str


class EvidenceResponse(BaseModel):
    id: str
    rank: int
    source_document: str
    page_number: int
    similarity_score: float
    snippet: str
    assessment: str
    insufficiency_reason: str | None = None
    stance: EvidenceStance = "candidate"
    evidence_quality: EvidenceQualityLabel = "Unsupported"
    evidence_quality_score: float = 0
    metadata: dict[str, Any] = Field(default_factory=dict)


class StatementResponse(BaseModel):
    id: str
    paragraph_index: int
    sentence_index: int
    text: str
    claim_reference: str | None = None
    status: ValidationStatus
    reasoning: str | None = None
    evidence_summary: str | None = None
    evidence_quality: EvidenceQualityLabel = "Unsupported"
    evidence_quality_score: float = 0
    quality_factors: dict[str, float] = Field(default_factory=dict)
    review_reason: str | None = None
    contradiction_summary: str | None = None
    validation_latency_ms: float = 0
    source_diversity: int = 0
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    supporting_evidence: list[EvidenceResponse] = Field(default_factory=list)
    contradicting_evidence: list[EvidenceResponse] = Field(default_factory=list)


class EvidenceQualityBreakdownResponse(BaseModel):
    strong: int = 0
    moderate: int = 0
    weak: int = 0
    unsupported: int = 0


class MetricsResponse(BaseModel):
    evidence_coverage: float = 0
    supported_statements: int = 0
    weak_statements: int = 0
    unsupported_statements: int = 0
    conflicting_statements: int = 0
    claims_requiring_review: int = 0
    total_statements: int = 0
    high_risk_items: int = 0
    low_source_diversity_statements: int = 0
    average_validation_latency_ms: float = 0
    evidence_quality: EvidenceQualityBreakdownResponse = Field(default_factory=EvidenceQualityBreakdownResponse)


class EvaluationResponse(BaseModel):
    evidence_precision: float = 0
    evidence_recall: float = 0
    unsupported_detection_accuracy: float = 0
    false_positive_rate: float = 0
    average_evidence_coverage: float = 0
    review_queue_accuracy: float = 0
    average_validation_latency_ms: float = 0
    label_basis: str = "silver heuristics"


class ProgressStageResponse(BaseModel):
    name: str
    status: Literal["pending", "in_progress", "completed", "failed"] = "pending"
    message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    items_completed: int = 0
    items_total: int = 0


class ProgressResponse(BaseModel):
    current_stage: str | None = None
    percent_complete: float = 0
    stages: list[ProgressStageResponse] = Field(default_factory=list)
    updated_at: datetime | None = None


class ReviewQueueItem(BaseModel):
    statement_id: str
    claim_reference: str
    status: ValidationStatus
    statement: str
    priority: int
    reason: str
    evidence_quality: EvidenceQualityLabel = "Unsupported"
    risk_level: ReviewRisk = "Low"
    source_diversity: int = 0


class DebugResponse(BaseModel):
    bundle_id: str
    data: dict[str, Any] = Field(default_factory=dict)


class ReportResponse(BaseModel):
    id: str
    status: str
    created_at: datetime
    updated_at: datetime
    analysis_paragraphs: list[str] = Field(default_factory=list)
    documents: list[DocumentResponse] = Field(default_factory=list)
    metrics: MetricsResponse = Field(default_factory=MetricsResponse)
    evaluation: EvaluationResponse = Field(default_factory=EvaluationResponse)
    progress: ProgressResponse = Field(default_factory=ProgressResponse)
    review_queue: list[ReviewQueueItem] = Field(default_factory=list)
    statements: list[StatementResponse] = Field(default_factory=list)
    export_path: str | None = None
    error_message: str | None = None
