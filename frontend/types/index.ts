export type ValidationStatus =
  | "Supported"
  | "Weak Evidence"
  | "Unsupported"
  | "Conflicting"
  | "Pending";

export type EvidenceQualityLabel = "Strong" | "Moderate" | "Weak" | "Unsupported";
export type EvidenceStance = "supporting" | "contradicting" | "candidate";
export type ReviewRisk = "Critical" | "High" | "Medium" | "Low";

export interface DocumentResponse {
  id: string;
  document_type: string;
  file_name: string;
  mime_type: string;
  page_count: number;
  download_url?: string | null;
  metadata: Record<string, unknown>;
}

export interface EvidenceResponse {
  id: string;
  rank: number;
  source_document: string;
  page_number: number;
  similarity_score: number;
  snippet: string;
  assessment: string;
  insufficiency_reason?: string | null;
  stance: EvidenceStance;
  evidence_quality: EvidenceQualityLabel;
  evidence_quality_score: number;
  metadata: Record<string, unknown>;
}

export interface StatementResponse {
  id: string;
  paragraph_index: number;
  sentence_index: number;
  text: string;
  claim_reference?: string | null;
  status: ValidationStatus;
  reasoning?: string | null;
  evidence_summary?: string | null;
  evidence_quality: EvidenceQualityLabel;
  evidence_quality_score: number;
  quality_factors: Record<string, number>;
  review_reason?: string | null;
  contradiction_summary?: string | null;
  validation_latency_ms: number;
  source_diversity: number;
  evidence: EvidenceResponse[];
  supporting_evidence: EvidenceResponse[];
  contradicting_evidence: EvidenceResponse[];
}

export interface EvidenceQualityBreakdownResponse {
  strong: number;
  moderate: number;
  weak: number;
  unsupported: number;
}

export interface MetricsResponse {
  evidence_coverage: number;
  supported_statements: number;
  weak_statements: number;
  unsupported_statements: number;
  conflicting_statements: number;
  claims_requiring_review: number;
  total_statements: number;
  high_risk_items: number;
  low_source_diversity_statements: number;
  average_validation_latency_ms: number;
  evidence_quality: EvidenceQualityBreakdownResponse;
}

export interface EvaluationResponse {
  evidence_precision: number;
  evidence_recall: number;
  unsupported_detection_accuracy: number;
  false_positive_rate: number;
  average_evidence_coverage: number;
  review_queue_accuracy: number;
  average_validation_latency_ms: number;
  label_basis: string;
}

export interface ProgressStageResponse {
  name: string;
  status: "pending" | "in_progress" | "completed" | "failed";
  message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  items_completed: number;
  items_total: number;
}

export interface ProgressResponse {
  current_stage?: string | null;
  percent_complete: number;
  stages: ProgressStageResponse[];
  updated_at?: string | null;
}

export interface ReviewQueueItem {
  statement_id: string;
  claim_reference: string;
  status: ValidationStatus;
  statement: string;
  priority: number;
  reason: string;
  evidence_quality: EvidenceQualityLabel;
  risk_level: ReviewRisk;
  source_diversity: number;
}

export interface ReportResponse {
  id: string;
  status: string;
  created_at: string;
  updated_at: string;
  analysis_paragraphs: string[];
  documents: DocumentResponse[];
  metrics: MetricsResponse;
  evaluation: EvaluationResponse;
  progress: ProgressResponse;
  review_queue: ReviewQueueItem[];
  statements: StatementResponse[];
  export_path?: string | null;
  error_message?: string | null;
}

export interface UploadResponse {
  bundle_id: string;
  status: string;
  documents: DocumentResponse[];
}

export interface AnalyzeResponse {
  bundle_id: string;
  status: string;
  message: string;
}

export interface DebugResponse {
  bundle_id: string;
  data: Record<string, unknown>;
}
