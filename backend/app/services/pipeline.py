from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import fitz
import numpy as np
from openai import OpenAI
from pydantic import BaseModel, Field
from sqlmodel import Session, delete, select

from app.core.config import Settings
from app.core.logging import logger
from app.models.entities import EvidenceLink, ReportBundle, SourceDocument, Statement, TextChunk, utc_now
from app.schemas.api import (
    EvaluationResponse,
    MetricsResponse,
    ProgressResponse,
    ProgressStageResponse,
    ReportResponse,
    ReviewQueueItem,
)
from app.services.exporter import PDFExportService

try:
    import faiss
except ImportError:  # pragma: no cover - fallback kept for environments without faiss
    faiss = None


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "with",
}

STATUS_PRIORITY = {
    "Conflicting": 1,
    "Unsupported": 2,
    "Weak Evidence": 3,
    "Supported": 4,
}

QUALITY_PRIORITY = {
    "Strong": 4,
    "Moderate": 3,
    "Weak": 2,
    "Unsupported": 1,
}

PIPELINE_STAGES = [
    "patent_analysis",
    "statement_extraction",
    "hybrid_retrieval",
    "cross_encoder_reranking",
    "evidence_validation",
    "contradiction_detection",
    "evidence_quality_scoring",
    "review_queue",
    "evaluation",
]

CONTRADICTION_PAIRS = [
    ("automatic", "manual"),
    ("rotate", "static"),
    ("rotates", "static"),
    ("encrypted", "plaintext"),
    ("encrypted", "plain"),
    ("validate", "bypass"),
    ("validates", "bypasses"),
    ("supports", "unsupported"),
    ("enabled", "disabled"),
    ("required", "optional"),
    ("always", "never"),
]

NEGATION_CUES = {
    "absent",
    "bypass",
    "bypasses",
    "denied",
    "disabled",
    "except",
    "manual",
    "never",
    "no",
    "not",
    "optional",
    "plain",
    "plaintext",
    "static",
    "without",
}


def clamp(value: float, minimum: float = 0.0, maximum: float = 1.0) -> float:
    return max(minimum, min(maximum, value))


def jsonable(model: BaseModel) -> dict[str, Any]:
    return json.loads(model.model_dump_json())


class ParsedPage(BaseModel):
    page_number: int
    text: str


class ParsedDocument(BaseModel):
    name: str
    document_type: Literal["patent", "product"]
    page_count: int
    metadata: dict[str, Any]
    pages: list[ParsedPage]

    @property
    def full_text(self) -> str:
        return "\n\n".join(page.text for page in self.pages if page.text.strip())


class ClaimRecord(BaseModel):
    claim_reference: str
    text: str
    page_number: int


class ChunkPayload(BaseModel):
    content: str
    document_id: str
    document_name: str
    document_type: str
    chunk_index: int
    page_number_start: int
    page_number_end: int
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvidenceQualityPayload(BaseModel):
    label: Literal["Strong", "Moderate", "Weak", "Unsupported"]
    score: float
    factors: dict[str, float] = Field(default_factory=dict)


class EvidenceMatch(BaseModel):
    chunk: ChunkPayload
    similarity_score: float
    snippet: str
    bm25_score: float = 0
    dense_score: float = 0
    rrf_score: float = 0
    reranker_score: float = 0
    retrieval_agreement: int = 0
    stance: Literal["supporting", "contradicting", "candidate"] = "candidate"
    query_type: Literal["support", "contradiction"] = "support"
    evidence_quality: EvidenceQualityPayload | None = None
    source_authority: float = 0


class ValidationPayload(BaseModel):
    status: Literal["Supported", "Weak Evidence", "Unsupported", "Conflicting"]
    reasoning: str
    evidence_summary: str
    insufficiency_reasons: list[str] = Field(default_factory=list)
    review_reason: str
    contradiction_summary: str | None = None
    evidence_quality: EvidenceQualityPayload
    source_diversity: int = 0
    validation_latency_ms: float = 0
    supporting_evidence: list[EvidenceMatch] = Field(default_factory=list)
    contradicting_evidence: list[EvidenceMatch] = Field(default_factory=list)


class ValidationBundle(BaseModel):
    paragraph_index: int
    sentence_index: int
    text: str
    claim_reference: str
    status: str
    reasoning: str
    evidence_summary: str
    evidence: list[EvidenceMatch] = Field(default_factory=list)
    evidence_quality: EvidenceQualityPayload = Field(
        default_factory=lambda: EvidenceQualityPayload(label="Unsupported", score=0, factors={})
    )
    review_reason: str = ""
    contradiction_summary: str | None = None
    source_diversity: int = 0
    validation_latency_ms: float = 0


class AnalysisArtifacts(BaseModel):
    analysis_paragraphs: list[str]
    validations: list[ValidationBundle]
    metrics: MetricsResponse
    evaluation: EvaluationResponse
    progress: ProgressResponse
    review_queue: list[ReviewQueueItem]
    debug: dict[str, Any]


@dataclass
class RetrievedCandidate:
    chunk: ChunkPayload
    bm25_score: float = 0
    dense_score: float = 0
    bm25_rank: int | None = None
    dense_rank: int | None = None
    rrf_score: float = 0
    reranker_score: float = 0
    query_type: Literal["support", "contradiction"] = "support"

    @property
    def retrieval_agreement(self) -> int:
        return sum(1 for rank in (self.bm25_rank, self.dense_rank) if rank is not None)


class StageArtifactStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            try:
                self.payload: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.payload = {}
        else:
            self.payload = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self.payload.get(key, default)

    def put(self, key: str, value: Any) -> None:
        self.payload[key] = value
        self.path.write_text(json.dumps(self.payload, indent=2), encoding="utf-8")

    def clear(self) -> None:
        self.payload = {}
        if self.path.exists():
            self.path.unlink()


class ProgressTracker:
    def __init__(self, session: Session, bundle: ReportBundle) -> None:
        self.session = session
        self.bundle = bundle
        existing = (bundle.debug_json or {}).get("progress") or {}
        stored_stages = {
            stage["name"]: ProgressStageResponse.model_validate(stage)
            for stage in existing.get("stages", [])
        }
        self.stages = [
            stored_stages.get(name) or ProgressStageResponse(name=name, status="pending")
            for name in PIPELINE_STAGES
        ]
        self.current_stage = existing.get("current_stage")

    def start(self, name: str, message: str, items_total: int = 0) -> None:
        stage = self._stage(name)
        stage.status = "in_progress"
        stage.message = message
        stage.started_at = stage.started_at or utc_now()
        stage.items_total = items_total or stage.items_total
        stage.completed_at = None
        self.current_stage = name
        self._persist()

    def advance(self, name: str, items_completed: int, items_total: int | None = None, message: str | None = None) -> None:
        stage = self._stage(name)
        stage.status = "in_progress"
        stage.items_completed = items_completed
        if items_total is not None:
            stage.items_total = items_total
        if message:
            stage.message = message
        self.current_stage = name
        self._persist()

    def complete(self, name: str, message: str | None = None, items_total: int | None = None) -> None:
        stage = self._stage(name)
        stage.status = "completed"
        if items_total is not None:
            stage.items_total = items_total
            stage.items_completed = items_total
        elif stage.items_total:
            stage.items_completed = stage.items_total
        stage.message = message or stage.message
        stage.completed_at = utc_now()
        self.current_stage = self._next_pending_stage()
        self._persist()

    def fail(self, name: str, message: str) -> None:
        stage = self._stage(name)
        stage.status = "failed"
        stage.message = message
        stage.completed_at = utc_now()
        self.current_stage = name
        self._persist()

    def snapshot(self) -> ProgressResponse:
        return ProgressResponse(
            current_stage=self.current_stage,
            percent_complete=self._percent_complete(),
            stages=self.stages,
            updated_at=utc_now(),
        )

    def _percent_complete(self) -> float:
        completed_units = 0.0
        for stage in self.stages:
            if stage.status == "completed":
                completed_units += 1.0
            elif stage.status == "in_progress" and stage.items_total:
                completed_units += min(stage.items_completed / max(stage.items_total, 1), 0.98)
        return round((completed_units / max(len(self.stages), 1)) * 100, 1)

    def _stage(self, name: str) -> ProgressStageResponse:
        for stage in self.stages:
            if stage.name == name:
                return stage
        raise KeyError(f"Unknown stage {name}")

    def _next_pending_stage(self) -> str | None:
        for stage in self.stages:
            if stage.status == "pending":
                return stage.name
        return None

    def _persist(self) -> None:
        payload = self.snapshot()
        debug_json = dict(self.bundle.debug_json or {})
        debug_json["progress"] = jsonable(payload)
        self.bundle.debug_json = debug_json
        self.bundle.updated_at = utc_now()
        self.session.add(self.bundle)
        self.session.commit()


class DocumentParser:
    def parse_file(self, path: Path, document_type: Literal["patent", "product"]) -> ParsedDocument:
        if path.suffix.lower() == ".pdf":
            return self._parse_pdf(path, document_type)
        return self._parse_text(path, document_type)

    def _parse_pdf(self, path: Path, document_type: Literal["patent", "product"]) -> ParsedDocument:
        pdf = fitz.open(path)
        try:
            pages = [
                ParsedPage(page_number=index + 1, text=page.get_text("text").strip())
                for index, page in enumerate(pdf)
            ]
            metadata = {key: value for key, value in (pdf.metadata or {}).items() if value}
        finally:
            pdf.close()
        return ParsedDocument(
            name=path.name,
            document_type=document_type,
            page_count=len(pages),
            metadata=metadata,
            pages=pages,
        )

    def _parse_text(self, path: Path, document_type: Literal["patent", "product"]) -> ParsedDocument:
        text = path.read_text(encoding="utf-8")
        pages = [
            ParsedPage(page_number=index + 1, text=page.strip())
            for index, page in enumerate(re.split(r"\n\s*---+\s*\n", text))
            if page.strip()
        ]
        if not pages:
            pages = [ParsedPage(page_number=1, text=text.strip())]
        return ParsedDocument(
            name=path.name,
            document_type=document_type,
            page_count=len(pages),
            metadata={"format": path.suffix.lower().lstrip(".") or "text"},
            pages=pages,
        )


class SemanticChunker:
    def __init__(self, target_words: int = 180, overlap_words: int = 45) -> None:
        self.target_words = target_words
        self.overlap_words = overlap_words

    def chunk_document(self, document_id: str, document: ParsedDocument) -> list[ChunkPayload]:
        chunks: list[ChunkPayload] = []
        current_words: list[str] = []
        current_pages: list[int] = []
        chunk_index = 0

        for page in document.pages:
            paragraphs = [segment.strip() for segment in re.split(r"\n\s*\n", page.text) if segment.strip()]
            if not paragraphs:
                paragraphs = [page.text.strip()] if page.text.strip() else []

            for paragraph in paragraphs:
                words = paragraph.split()
                if current_words and len(current_words) + len(words) > self.target_words:
                    content = " ".join(current_words).strip()
                    if content:
                        chunks.append(
                            ChunkPayload(
                                content=content,
                                document_id=document_id,
                                document_name=document.name,
                                document_type=document.document_type,
                                chunk_index=chunk_index,
                                page_number_start=min(current_pages),
                                page_number_end=max(current_pages),
                                metadata={"word_count": len(current_words)},
                            )
                        )
                        chunk_index += 1
                    current_words = current_words[-self.overlap_words :]
                    current_pages = current_pages[-1:] if current_pages else []

                current_words.extend(words)
                current_pages.append(page.page_number)

        if current_words:
            chunks.append(
                ChunkPayload(
                    content=" ".join(current_words).strip(),
                    document_id=document_id,
                    document_name=document.name,
                    document_type=document.document_type,
                    chunk_index=chunk_index,
                    page_number_start=min(current_pages) if current_pages else 1,
                    page_number_end=max(current_pages) if current_pages else 1,
                    metadata={"word_count": len(current_words)},
                )
            )

        return chunks


class EmbeddingService:
    def __init__(self, settings: Settings, use_mock: bool = False, batch_size: int = 24) -> None:
        self.settings = settings
        self.use_mock = use_mock or not settings.openai_api_key
        self.client = OpenAI(api_key=settings.openai_api_key) if settings.openai_api_key and not self.use_mock else None
        self.dimension = 256
        self.batch_size = batch_size

    def embed_texts(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)

        if self.client:
            vectors: list[list[float]] = []
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start : start + self.batch_size]
                response = self.client.embeddings.create(
                    model=self.settings.openai_embedding_model,
                    input=batch,
                )
                vectors.extend(item.embedding for item in response.data)
            return self._normalize(np.asarray(vectors, dtype=np.float32))

        vectors = np.asarray([self._local_embedding(text) for text in texts], dtype=np.float32)
        return self._normalize(vectors)

    def _local_embedding(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dimension, dtype=np.float32)
        tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
            index = int(digest[:8], 16) % self.dimension
            vector[index] += 1.0
        if not tokens:
            vector[0] = 1.0
        return vector

    def _normalize(self, vectors: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return vectors / norms


class VectorIndex:
    def __init__(self, vectors: np.ndarray, payloads: list[ChunkPayload], index_path: Path | None = None) -> None:
        self.payloads = payloads
        self.vectors = vectors.astype(np.float32)
        self.index_path = index_path
        if faiss and len(self.payloads):
            self.index = faiss.IndexFlatIP(self.vectors.shape[1])
            self.index.add(self.vectors)
            if index_path:
                index_path.parent.mkdir(parents=True, exist_ok=True)
                faiss.write_index(self.index, str(index_path))
        else:
            self.index = None

    def search(self, query_vector: np.ndarray, limit: int = 5) -> list[tuple[ChunkPayload, float]]:
        if len(self.payloads) == 0:
            return []
        query = query_vector.astype(np.float32).reshape(1, -1)

        if self.index is not None:
            scores, indices = self.index.search(query, min(limit, len(self.payloads)))
            return [
                (self.payloads[idx], float(score))
                for idx, score in zip(indices[0], scores[0], strict=False)
                if idx != -1
            ]

        similarities = self.vectors @ query.T
        ranked = np.argsort(similarities[:, 0])[::-1][:limit]
        return [(self.payloads[idx], float(similarities[idx, 0])) for idx in ranked]


class RetrievalCache:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if self.path.exists():
            try:
                self.payload = json.loads(self.path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                self.payload = {}
        else:
            self.payload = {}

    def get(self, key: str) -> list[dict[str, Any]] | None:
        with self._lock:
            value = self.payload.get(key)
            if value is None:
                return None
            return list(value)

    def put(self, key: str, value: list[dict[str, Any]]) -> None:
        with self._lock:
            self.payload[key] = value
            self.path.write_text(json.dumps(self.payload, indent=2), encoding="utf-8")

    def clear(self) -> None:
        with self._lock:
            self.payload = {}
            if self.path.exists():
                self.path.unlink()


class BM25Retriever:
    def __init__(self, payloads: list[ChunkPayload]) -> None:
        self.payloads = payloads
        self.term_frequencies: list[Counter[str]] = []
        self.document_frequency: Counter[str] = Counter()
        self.document_lengths: list[int] = []

        for payload in payloads:
            tokens = self._keywords(payload.content)
            frequencies = Counter(tokens)
            self.term_frequencies.append(frequencies)
            self.document_lengths.append(len(tokens))
            for token in frequencies:
                self.document_frequency[token] += 1

        self.avg_length = sum(self.document_lengths) / max(len(self.document_lengths), 1)

    def search(self, query_text: str, limit: int = 10) -> list[tuple[ChunkPayload, float]]:
        query_terms = self._keywords(query_text)
        scored: list[tuple[ChunkPayload, float]] = []
        total_docs = len(self.payloads)
        k1 = 1.5
        b = 0.75

        for payload, frequencies, doc_length in zip(
            self.payloads,
            self.term_frequencies,
            self.document_lengths,
            strict=False,
        ):
            score = 0.0
            for term in query_terms:
                tf = frequencies.get(term, 0)
                if tf == 0:
                    continue
                doc_freq = self.document_frequency.get(term, 0)
                idf = math.log(1 + ((total_docs - doc_freq + 0.5) / (doc_freq + 0.5)))
                denominator = tf + k1 * (1 - b + b * (doc_length / max(self.avg_length, 1)))
                score += idf * ((tf * (k1 + 1)) / max(denominator, 1e-6))
            if score > 0:
                scored.append((payload, score))

        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit]

    def _keywords(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-zA-Z0-9]+", text.lower()) if token not in STOPWORDS]


class CrossEncoderReranker:
    def rerank(
        self,
        query_text: str,
        claim_text: str,
        candidates: list[RetrievedCandidate],
        query_type: Literal["support", "contradiction"],
    ) -> list[RetrievedCandidate]:
        reranked: list[RetrievedCandidate] = []
        for candidate in candidates:
            candidate.reranker_score = self._score_pair(query_text, claim_text, candidate, query_type)
            reranked.append(candidate)
        reranked.sort(key=lambda item: (item.reranker_score, item.rrf_score, item.dense_score), reverse=True)
        return reranked

    def _score_pair(
        self,
        query_text: str,
        claim_text: str,
        candidate: RetrievedCandidate,
        query_type: Literal["support", "contradiction"],
    ) -> float:
        query_terms = set(self._keywords(query_text))
        claim_terms = set(self._keywords(claim_text))
        passage_text = candidate.chunk.content.lower()
        passage_terms = set(self._keywords(candidate.chunk.content))

        lexical_overlap = len(query_terms & passage_terms) / max(len(query_terms), 1)
        claim_coverage = len(claim_terms & passage_terms) / max(len(claim_terms), 1) if claim_terms else lexical_overlap
        dense_component = clamp(candidate.dense_score)
        bm25_component = candidate.bm25_score / (candidate.bm25_score + 5) if candidate.bm25_score > 0 else 0
        retrieval_agreement = candidate.retrieval_agreement / 2
        phrase_bonus = 0.12 if any(phrase in passage_text for phrase in self._phrases(query_text)) else 0.0
        contradiction_bonus = self._contradiction_bonus(query_text, passage_text) if query_type == "contradiction" else 0.0

        score = (
            (0.25 * lexical_overlap)
            + (0.20 * claim_coverage)
            + (0.22 * dense_component)
            + (0.17 * bm25_component)
            + (0.10 * retrieval_agreement)
            + phrase_bonus
            + contradiction_bonus
        )
        return round(clamp(score), 4)

    def _keywords(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-zA-Z0-9]+", text.lower()) if token not in STOPWORDS]

    def _phrases(self, text: str) -> list[str]:
        tokens = self._keywords(text)
        phrases: list[str] = []
        for index in range(len(tokens) - 1):
            phrases.append(f"{tokens[index]} {tokens[index + 1]}")
        return phrases[:6]

    def _contradiction_bonus(self, query_text: str, passage_text: str) -> float:
        bonus = 0.0
        query_lower = query_text.lower()
        for left, right in CONTRADICTION_PAIRS:
            if left in query_lower and right in passage_text:
                bonus += 0.05
            if right in query_lower and left in passage_text:
                bonus += 0.05
        if any(cue in passage_text for cue in NEGATION_CUES):
            bonus += 0.03
        return min(bonus, 0.16)


class HybridRetriever:
    def __init__(
        self,
        settings: Settings,
        embedding_service: EmbeddingService,
        bundle_id: str,
        payloads: list[ChunkPayload],
        vectors: np.ndarray,
    ) -> None:
        self.settings = settings
        self.embedding_service = embedding_service
        self.payloads = payloads
        self.chunk_lookup = {(chunk.document_id, chunk.chunk_index): chunk for chunk in payloads}
        self.keyword = BM25Retriever(payloads)
        self.vector_index = VectorIndex(vectors, payloads, settings.index_root / f"{bundle_id}-product.faiss")
        self.reranker = CrossEncoderReranker()
        self.cache = RetrievalCache(settings.index_root / f"{bundle_id}-retrieval-cache.json")

    def clear_cache(self) -> None:
        self.cache.clear()

    def search(
        self,
        query_text: str,
        query_vector: np.ndarray,
        claim_text: str,
        limit: int = 4,
        candidate_limit: int = 10,
        query_type: Literal["support", "contradiction"] = "support",
    ) -> list[EvidenceMatch]:
        if not self.payloads:
            return []

        cache_key = hashlib.sha256(
            f"{query_type}|{query_text}|{claim_text}|{limit}|{candidate_limit}".encode("utf-8")
        ).hexdigest()
        cached = self.cache.get(cache_key)
        if cached is not None:
            return [EvidenceMatch.model_validate(item) for item in cached]

        bm25_results = self.keyword.search(query_text, limit=candidate_limit)
        dense_results = self.vector_index.search(query_vector, limit=candidate_limit)
        merged = self._rrf_merge(bm25_results, dense_results, query_type=query_type)
        reranked = self.reranker.rerank(query_text, claim_text, merged, query_type=query_type)

        matches = [
            EvidenceMatch(
                chunk=candidate.chunk,
                similarity_score=candidate.reranker_score,
                snippet=self._snippet(candidate.chunk.content, query_text),
                bm25_score=round(candidate.bm25_score, 4),
                dense_score=round(candidate.dense_score, 4),
                rrf_score=round(candidate.rrf_score, 4),
                reranker_score=round(candidate.reranker_score, 4),
                retrieval_agreement=candidate.retrieval_agreement,
                query_type=query_type,
            )
            for candidate in reranked[:limit]
        ]
        self.cache.put(cache_key, [jsonable(match) for match in matches])
        return matches

    def _rrf_merge(
        self,
        bm25_results: list[tuple[ChunkPayload, float]],
        dense_results: list[tuple[ChunkPayload, float]],
        query_type: Literal["support", "contradiction"],
    ) -> list[RetrievedCandidate]:
        merged: dict[tuple[str, int], RetrievedCandidate] = {}
        constant = 60

        for rank, (payload, score) in enumerate(bm25_results, start=1):
            key = (payload.document_id, payload.chunk_index)
            candidate = merged.setdefault(key, RetrievedCandidate(chunk=payload, query_type=query_type))
            candidate.bm25_score = score
            candidate.bm25_rank = rank
            candidate.rrf_score += 1 / (constant + rank)

        for rank, (payload, score) in enumerate(dense_results, start=1):
            key = (payload.document_id, payload.chunk_index)
            candidate = merged.setdefault(key, RetrievedCandidate(chunk=payload, query_type=query_type))
            candidate.dense_score = score
            candidate.dense_rank = rank
            candidate.rrf_score += 1 / (constant + rank)

        return list(merged.values())

    def _snippet(self, content: str, query: str) -> str:
        sentences = re.split(r"(?<=[.!?])\s+", content)
        if not sentences:
            return content[:320]
        query_terms = set(self._keywords(query))
        ranked = sorted(
            sentences,
            key=lambda sentence: len(query_terms & set(self._keywords(sentence))),
            reverse=True,
        )
        snippet = ranked[0].strip() if ranked else content[:320]
        return snippet[:320]

    def _keywords(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-zA-Z0-9]+", text.lower()) if token not in STOPWORDS]


class PatentAnalysisService:
    def __init__(self, settings: Settings, use_mock: bool = False) -> None:
        self.settings = settings
        self.use_mock = use_mock or not settings.openai_api_key
        self.client = OpenAI(api_key=settings.openai_api_key) if settings.openai_api_key and not self.use_mock else None

    def generate_analysis(
        self,
        patent_document: ParsedDocument,
        product_document: ParsedDocument,
        claim_matches: list[dict[str, Any]],
    ) -> tuple[list[str], dict[str, Any]]:
        if self.client:
            prompt = self._analysis_prompt(patent_document, product_document, claim_matches)
            response = self.client.responses.create(
                model=self.settings.openai_model,
                instructions=(
                    "You are preparing a cautious internal patent-analysis draft for attorney validation. "
                    "Write 4 to 6 concise paragraphs. Each sentence should map a claim observation to product evidence, "
                    "and explicitly note missing support or uncertainty where applicable."
                ),
                input=prompt,
            )
            paragraphs = [segment.strip() for segment in response.output_text.split("\n\n") if segment.strip()]
            return paragraphs, {
                "mode": "openai",
                "model": self.settings.openai_model,
                "analysis_prompt": prompt,
                "analysis_output": response.output_text,
            }

        paragraphs = self._mock_analysis(claim_matches, patent_document, product_document)
        return paragraphs, {"mode": "mock", "analysis_prompt": "hybrid-analysis-summary"}

    def _analysis_prompt(
        self,
        patent_document: ParsedDocument,
        product_document: ParsedDocument,
        claim_matches: list[dict[str, Any]],
    ) -> str:
        summaries = []
        for match in claim_matches[:8]:
            top_match = match["matches"][0] if match["matches"] else None
            summaries.append(
                "\n".join(
                    [
                        f"{match['claim_reference']}: {match['claim_text']}",
                        f"Top evidence quality: {match['top_quality']}",
                        (
                            f"Best evidence: {top_match['document']} page {top_match['page']} | {top_match['snippet']}"
                            if top_match
                            else "Best evidence: none retrieved."
                        ),
                    ]
                )
            )

        return "\n\n".join(
            [
                f"Patent document: {patent_document.name}",
                f"Product document: {product_document.name}",
                "Claim match summaries:",
                "\n\n".join(summaries),
            ]
        )

    def _mock_analysis(
        self,
        claim_matches: list[dict[str, Any]],
        patent_document: ParsedDocument,
        product_document: ParsedDocument,
    ) -> list[str]:
        if not claim_matches:
            return [
                f"The uploaded patent ({patent_document.name}) and product documentation ({product_document.name}) parsed successfully, but no structured claims were extracted for comparison.",
                "Attorney review is required because the validation pipeline could not anchor the analysis to specific patent claims.",
            ]

        paragraphs: list[str] = []
        for group_index in range(0, min(len(claim_matches), 6), 2):
            group = claim_matches[group_index : group_index + 2]
            sentences = []
            for claim in group:
                evidence = claim["matches"][0] if claim["matches"] else None
                quality = claim["top_quality"]
                if quality == "Strong" and evidence:
                    sentences.append(
                        f"{claim['claim_reference']} appears supported because {evidence['document']} page {evidence['page']} explicitly describes overlapping functionality: {evidence['snippet']}"
                    )
                elif quality == "Moderate" and evidence:
                    sentences.append(
                        f"{claim['claim_reference']} has partial support. The best product passage is directionally aligned but not fully explicit: {evidence['snippet']}"
                    )
                else:
                    snippet = evidence["snippet"] if evidence else "No matching evidence was retrieved."
                    sentences.append(
                        f"{claim['claim_reference']} remains uncertain because the current evidence is weak or incomplete: {snippet}"
                    )
            paragraphs.append(" ".join(sentences))

        if len(paragraphs) < 2:
            paragraphs.append(
                "Several claim mappings still require attorney attention because the retrieved evidence is narrow, incomplete, or conflicting."
            )
        return paragraphs


class AtomicStatementExtractor:
    def extract(self, paragraphs: list[str]) -> list[dict[str, Any]]:
        statements: list[dict[str, Any]] = []
        sentence_pattern = re.compile(r"(?<=[.!?])\s+")
        for paragraph_index, paragraph in enumerate(paragraphs):
            raw_sentences = [piece.strip() for piece in sentence_pattern.split(paragraph) if piece.strip()]
            sentence_index = 0
            for raw_sentence in raw_sentences:
                clauses = [segment.strip() for segment in re.split(r";|\n", raw_sentence) if segment.strip()]
                for clause in clauses:
                    statement = clause if clause.endswith((".", "!", "?")) else f"{clause}."
                    statements.append(
                        {
                            "paragraph_index": paragraph_index,
                            "sentence_index": sentence_index,
                            "text": statement,
                        }
                    )
                    sentence_index += 1
        return statements


class ContradictionDetector:
    def build_query(self, statement_text: str, claim_text: str) -> str:
        statement_terms = self._keywords(statement_text)
        expansions: list[str] = []
        statement_lower = statement_text.lower()
        for left, right in CONTRADICTION_PAIRS:
            if left in statement_lower:
                expansions.append(right)
            if right in statement_lower:
                expansions.append(left)
        expansions.extend(["not", "without", "manual", "disabled", "static"])
        return " ".join([statement_text, claim_text, *expansions[:6]])

    def filter_matches(self, statement_text: str, matches: list[EvidenceMatch]) -> list[EvidenceMatch]:
        contradictory: list[EvidenceMatch] = []
        for match in matches:
            score = self._score(statement_text, match.snippet)
            if score >= 0.42:
                match.stance = "contradicting"
                contradictory.append(match)
        contradictory.sort(key=lambda item: (self._score(statement_text, item.snippet), item.reranker_score), reverse=True)
        return contradictory[:2]

    def _score(self, statement_text: str, snippet: str) -> float:
        statement_lower = statement_text.lower()
        snippet_lower = snippet.lower()
        statement_terms = set(self._keywords(statement_text))
        snippet_terms = set(self._keywords(snippet))
        overlap = len(statement_terms & snippet_terms) / max(len(statement_terms), 1)
        pair_hits = sum(
            1
            for left, right in CONTRADICTION_PAIRS
            if (left in statement_lower and right in snippet_lower) or (right in statement_lower and left in snippet_lower)
        )
        negation_hits = sum(1 for cue in NEGATION_CUES if cue in snippet_lower)
        score = (0.46 * overlap) + (0.22 * min(pair_hits, 2)) + (0.08 * min(negation_hits, 2))
        return clamp(score)

    def _keywords(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-zA-Z0-9]+", text.lower()) if token not in STOPWORDS]


class EvidenceQualityScorer:
    def score(self, statement_text: str, claim_text: str, evidence: EvidenceMatch) -> EvidenceQualityPayload:
        statement_terms = set(self._keywords(statement_text))
        claim_terms = set(self._keywords(claim_text))
        snippet_terms = set(self._keywords(evidence.snippet))
        coverage_terms = claim_terms or statement_terms

        retrieval_agreement = evidence.retrieval_agreement / 2
        reranker_score = evidence.reranker_score
        source_authority = 0.92 if evidence.chunk.document_type == "product" else 0.68
        citation_complete = 1.0 if evidence.chunk.page_number_start and evidence.chunk.document_name else 0.45
        claim_coverage = len(coverage_terms & snippet_terms) / max(len(coverage_terms), 1)
        semantic_support = clamp(evidence.dense_score)

        score = clamp(
            (0.18 * retrieval_agreement)
            + (0.24 * reranker_score)
            + (0.12 * source_authority)
            + (0.12 * citation_complete)
            + (0.18 * claim_coverage)
            + (0.16 * semantic_support)
        )

        if score >= 0.8:
            label = "Strong"
        elif score >= 0.64:
            label = "Moderate"
        elif score >= 0.46:
            label = "Weak"
        else:
            label = "Unsupported"

        factors = {
            "retrieval_agreement": round(retrieval_agreement, 3),
            "reranker_score": round(reranker_score, 3),
            "source_authority": round(source_authority, 3),
            "citation_completeness": round(citation_complete, 3),
            "claim_coverage": round(claim_coverage, 3),
            "semantic_support": round(semantic_support, 3),
        }
        return EvidenceQualityPayload(label=label, score=round(score, 3), factors=factors)

    def aggregate(self, evidence: list[EvidenceMatch], source_diversity: int) -> EvidenceQualityPayload:
        if not evidence:
            return EvidenceQualityPayload(
                label="Unsupported",
                score=0,
                factors={
                    "retrieval_agreement": 0,
                    "reranker_score": 0,
                    "source_authority": 0,
                    "citation_completeness": 0,
                    "claim_coverage": 0,
                    "semantic_support": 0,
                    "source_diversity": 0,
                },
            )

        scored = [match.evidence_quality for match in evidence if match.evidence_quality is not None]
        best = max((item.score for item in scored), default=0)
        average = sum(item.score for item in scored) / max(len(scored), 1)
        diversity_component = min(source_diversity / 3, 1)
        aggregate_score = clamp((0.64 * best) + (0.28 * average) + (0.08 * diversity_component))

        if aggregate_score >= 0.8:
            label = "Strong"
        elif aggregate_score >= 0.64:
            label = "Moderate"
        elif aggregate_score >= 0.46:
            label = "Weak"
        else:
            label = "Unsupported"

        top_factors = dict(scored[0].factors if scored else {})
        top_factors["source_diversity"] = round(diversity_component, 3)
        return EvidenceQualityPayload(label=label, score=round(aggregate_score, 3), factors=top_factors)

    def _keywords(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-zA-Z0-9]+", text.lower()) if token not in STOPWORDS]


class StatementValidator:
    def __init__(self) -> None:
        self.quality_scorer = EvidenceQualityScorer()

    def validate(
        self,
        statement_text: str,
        claim_reference: str,
        claim_text: str,
        supporting: list[EvidenceMatch],
        contradicting: list[EvidenceMatch],
        latency_ms: float,
    ) -> ValidationPayload:
        for evidence in supporting:
            evidence.stance = "supporting"
            evidence.source_authority = 0.92 if evidence.chunk.document_type == "product" else 0.68
            evidence.evidence_quality = self.quality_scorer.score(statement_text, claim_text, evidence)

        for evidence in contradicting:
            evidence.stance = "contradicting"
            evidence.source_authority = 0.92 if evidence.chunk.document_type == "product" else 0.68
            evidence.evidence_quality = self.quality_scorer.score(statement_text, claim_text, evidence)

        supporting = [match for match in supporting if match.evidence_quality is not None]
        supporting.sort(
            key=lambda item: (
                QUALITY_PRIORITY[item.evidence_quality.label],
                item.evidence_quality.score,
                item.reranker_score,
            ),
            reverse=True,
        )
        contradicting.sort(
            key=lambda item: (item.evidence_quality.score if item.evidence_quality else 0, item.reranker_score),
            reverse=True,
        )

        source_diversity = len(
            {
                (item.chunk.document_name, item.chunk.page_number_start, item.chunk.page_number_end)
                for item in supporting[:3]
            }
        )
        statement_quality = self.quality_scorer.aggregate(supporting[:3], source_diversity)
        top_support = supporting[0] if supporting else None
        top_contradiction = contradicting[0] if contradicting else None

        if top_support and top_contradiction and top_support.evidence_quality.score >= 0.52:
            status = "Conflicting"
        elif top_support and statement_quality.label in {"Strong", "Moderate"}:
            status = "Supported"
        elif top_support and statement_quality.label == "Weak":
            status = "Weak Evidence"
        else:
            status = "Unsupported"

        reasoning = self._reasoning(
            status=status,
            statement_text=statement_text,
            claim_reference=claim_reference,
            top_support=top_support,
            top_contradiction=top_contradiction,
            statement_quality=statement_quality,
        )
        evidence_summary = self._summary(status, claim_reference, top_support, top_contradiction, statement_quality)
        insufficiency_reasons = [] if status == "Supported" else self._insufficiency_reasons(statement_text, supporting)
        contradiction_summary = None
        if top_support and top_contradiction:
            contradiction_summary = (
                f"{top_support.chunk.document_name} page {top_support.chunk.page_number_start} supports the statement, "
                f"but {top_contradiction.chunk.document_name} page {top_contradiction.chunk.page_number_start} presents conflicting behavior."
            )

        review_reason = self._review_reason(status, statement_quality, source_diversity, contradiction_summary)
        return ValidationPayload(
            status=status,
            reasoning=reasoning,
            evidence_summary=evidence_summary,
            insufficiency_reasons=insufficiency_reasons,
            review_reason=review_reason,
            contradiction_summary=contradiction_summary,
            evidence_quality=statement_quality,
            source_diversity=source_diversity,
            validation_latency_ms=round(latency_ms, 1),
            supporting_evidence=supporting[:3],
            contradicting_evidence=contradicting[:2],
        )

    def _reasoning(
        self,
        status: str,
        statement_text: str,
        claim_reference: str,
        top_support: EvidenceMatch | None,
        top_contradiction: EvidenceMatch | None,
        statement_quality: EvidenceQualityPayload,
    ) -> str:
        if status == "Conflicting" and top_support and top_contradiction:
            return (
                f"Conflicting evidence because {top_support.chunk.document_name} page {top_support.chunk.page_number_start} supports "
                f"{claim_reference}, while {top_contradiction.chunk.document_name} page {top_contradiction.chunk.page_number_start} "
                f"describes the opposite or a materially inconsistent behavior."
            )
        if status == "Supported" and top_support and top_support.evidence_quality:
            return (
                f"Supported because {top_support.chunk.document_name} page {top_support.chunk.page_number_start} explicitly describes "
                f"behavior matching {claim_reference}. The passage earned {top_support.evidence_quality.label.lower()} evidence quality "
                f"with reranker score {top_support.evidence_quality.factors['reranker_score']:.2f} and claim coverage "
                f"{top_support.evidence_quality.factors['claim_coverage']:.2f}."
            )
        if status == "Weak Evidence" and top_support and top_support.evidence_quality:
            return (
                f"Weak evidence because {top_support.chunk.document_name} page {top_support.chunk.page_number_start} is related to "
                f"{claim_reference}, but it only partially covers the statement. The best passage scored "
                f"{top_support.evidence_quality.factors['claim_coverage']:.2f} for claim coverage, which is not explicit enough for attorney trust."
            )
        if top_support:
            return (
                f"Unsupported because no retrieved passage explicitly substantiates this statement. The closest passage in "
                f"{top_support.chunk.document_name} page {top_support.chunk.page_number_start} is adjacent in topic but does not make the claimed behavior explicit."
            )
        return (
            f"Unsupported because no retrieved document explicitly addresses the operative terms in this statement for {claim_reference}."
        )

    def _summary(
        self,
        status: str,
        claim_reference: str,
        top_support: EvidenceMatch | None,
        top_contradiction: EvidenceMatch | None,
        statement_quality: EvidenceQualityPayload,
    ) -> str:
        if status == "Conflicting" and top_support and top_contradiction:
            return (
                f"{claim_reference} needs attorney review because strong supporting and contradicting passages were both retrieved."
            )
        if top_support:
            return (
                f"{claim_reference} is {status.lower()} with {statement_quality.label.lower()} evidence quality anchored to "
                f"{top_support.chunk.document_name} page {top_support.chunk.page_number_start}."
            )
        return f"{claim_reference} is unsupported because no product passage was retrieved."

    def _review_reason(
        self,
        status: str,
        quality: EvidenceQualityPayload,
        source_diversity: int,
        contradiction_summary: str | None,
    ) -> str:
        if contradiction_summary:
            return "Attorney attention required because the retrieved record contains both supporting and contradicting passages."
        if status == "Unsupported":
            return "Attorney attention required because the statement lacks explicit documentary support."
        if status == "Weak Evidence":
            return "Attorney attention required because the best evidence is only partially aligned with the claim."
        if source_diversity < 2:
            return "Attorney attention recommended because the conclusion depends on a narrow slice of evidence with low source diversity."
        if quality.label == "Moderate":
            return "Attorney spot-check recommended because the claim depends on moderate-quality evidence rather than strong corroboration."
        return "Attorney review is optional."

    def _insufficiency_reasons(self, statement_text: str, evidence: list[EvidenceMatch]) -> list[str]:
        if not evidence:
            return ["No relevant supporting passages were retrieved."]
        statement_terms = set(self._keywords(statement_text))
        reasons: list[str] = []
        for match in evidence[:3]:
            snippet_terms = set(self._keywords(match.snippet))
            missing = sorted(statement_terms - snippet_terms)
            if missing:
                reasons.append(f"Missing or indirect support for: {', '.join(missing[:5])}.")
        return reasons or ["The retrieved passages are related but do not make the statement explicit."]

    def _keywords(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-zA-Z0-9]+", text.lower()) if token not in STOPWORDS]


class ReviewQueueService:
    def build(self, validations: list[ValidationBundle]) -> list[ReviewQueueItem]:
        ranked: list[tuple[float, ReviewQueueItem]] = []
        for validation in validations:
            quality_label = validation.evidence_quality.label
            base_score = {
                "Conflicting": 100,
                "Unsupported": 85,
                "Weak Evidence": 72,
                "Supported": 36,
            }[validation.status]
            quality_penalty = {
                "Strong": 0,
                "Moderate": 6,
                "Weak": 12,
                "Unsupported": 18,
            }[quality_label]
            diversity_penalty = 10 if validation.source_diversity < 2 and validation.evidence else 0
            contradiction_bonus = 16 if validation.contradiction_summary else 0
            risk_score = base_score + quality_penalty + diversity_penalty + contradiction_bonus

            needs_review = (
                validation.status != "Supported"
                or validation.source_diversity < 2
                or quality_label in {"Weak", "Unsupported"}
            )
            if not needs_review:
                continue

            risk_level = self._risk_level(risk_score)
            item = ReviewQueueItem(
                statement_id="",
                claim_reference=validation.claim_reference or "Claim Review",
                status=validation.status,
                statement=validation.text,
                priority=0,
                reason=validation.review_reason or "Attorney review recommended.",
                evidence_quality=quality_label,
                risk_level=risk_level,
                source_diversity=validation.source_diversity,
            )
            ranked.append((risk_score, item))

        ranked.sort(key=lambda item: item[0], reverse=True)
        review_queue: list[ReviewQueueItem] = []
        for index, (_, item) in enumerate(ranked, start=1):
            item.priority = index
            review_queue.append(item)
        return review_queue

    def _risk_level(self, risk_score: float) -> Literal["Critical", "High", "Medium", "Low"]:
        if risk_score >= 95:
            return "Critical"
        if risk_score >= 78:
            return "High"
        if risk_score >= 58:
            return "Medium"
        return "Low"


class EvaluationService:
    def build(self, validations: list[ValidationBundle], review_queue: list[ReviewQueueItem]) -> EvaluationResponse:
        if not validations:
            return EvaluationResponse()

        supporting_evidence = [
            evidence
            for validation in validations
            for evidence in validation.evidence
            if evidence.stance == "supporting"
        ]
        retrieved_supporting = len(supporting_evidence)
        high_quality_supporting = sum(
            1
            for evidence in supporting_evidence
            if evidence.evidence_quality and evidence.evidence_quality.label in {"Strong", "Moderate"}
        )
        evidence_precision = (high_quality_supporting / retrieved_supporting) * 100 if retrieved_supporting else 0

        statements_with_support = sum(
            1
            for validation in validations
            if any(
                evidence.stance == "supporting"
                and evidence.evidence_quality
                and evidence.evidence_quality.label in {"Strong", "Moderate"}
                for evidence in validation.evidence
            )
        )
        evidence_recall = (statements_with_support / len(validations)) * 100

        silver_unsupported = [
            validation.evidence_quality.score < 0.46 or not any(evidence.stance == "supporting" for evidence in validation.evidence)
            for validation in validations
        ]
        predicted_unsupported = [validation.status in {"Unsupported", "Conflicting"} for validation in validations]
        unsupported_detection_accuracy = (
            sum(1 for gold, predicted in zip(silver_unsupported, predicted_unsupported, strict=False) if gold == predicted)
            / len(validations)
        ) * 100

        false_positives = sum(
            1
            for gold, validation in zip(silver_unsupported, validations, strict=False)
            if gold and validation.status == "Supported"
        )
        negative_cases = sum(1 for item in silver_unsupported if item)
        false_positive_rate = (false_positives / negative_cases) * 100 if negative_cases else 0

        average_coverage = (
            sum(validation.evidence_quality.factors.get("claim_coverage", 0) for validation in validations) / len(validations)
        ) * 100

        top_review_items = review_queue[: min(5, len(review_queue))]
        review_queue_accuracy = 0.0
        if top_review_items:
            review_queue_accuracy = (
                sum(1 for item in top_review_items if item.status != "Supported" or item.source_diversity < 2)
                / len(top_review_items)
            ) * 100

        average_validation_latency = sum(validation.validation_latency_ms for validation in validations) / len(validations)

        return EvaluationResponse(
            evidence_precision=round(evidence_precision, 1),
            evidence_recall=round(evidence_recall, 1),
            unsupported_detection_accuracy=round(unsupported_detection_accuracy, 1),
            false_positive_rate=round(false_positive_rate, 1),
            average_evidence_coverage=round(average_coverage, 1),
            review_queue_accuracy=round(review_queue_accuracy, 1),
            average_validation_latency_ms=round(average_validation_latency, 1),
            label_basis="silver heuristics derived from hybrid retrieval, reranker scores, and contradiction signals",
        )


class EvidenceValidationPipeline:
    def __init__(self, session: Session, settings: Settings, use_mock: bool = False) -> None:
        self.session = session
        self.settings = settings
        self.use_mock = use_mock or not settings.openai_api_key
        self.parser = DocumentParser()
        self.chunker = SemanticChunker()
        self.embedding_service = EmbeddingService(settings, use_mock=use_mock)
        self.analysis_service = PatentAnalysisService(settings, use_mock=use_mock)
        self.statement_extractor = AtomicStatementExtractor()
        self.contradiction_detector = ContradictionDetector()
        self.validator = StatementValidator()
        self.review_queue_service = ReviewQueueService()
        self.evaluation_service = EvaluationService()
        self.exporter = PDFExportService()

    def run(self, bundle_id: str, force_reanalyze: bool = False) -> AnalysisArtifacts:
        bundle = self._get_bundle(bundle_id)
        artifact_store = StageArtifactStore(self.settings.index_root / f"{bundle_id}-artifacts.json")
        if force_reanalyze:
            self._clear_analysis(bundle_id)
            artifact_store.clear()

        documents = self.session.exec(
            select(SourceDocument).where(SourceDocument.bundle_id == bundle_id)
        ).all()
        if len(documents) < 2:
            raise ValueError("A patent document and a product document are both required before analysis.")

        patent_record = next(doc for doc in documents if doc.document_type == "patent")
        product_record = next(doc for doc in documents if doc.document_type == "product")
        tracker = ProgressTracker(self.session, bundle)
        stage_timings: dict[str, float] = {}

        tracker.start("patent_analysis", "Parsing documents and preparing the draft patent analysis.")
        start = time.perf_counter()
        patent_doc, product_doc = self._load_or_parse_documents(artifact_store, patent_record, product_record)
        claim_catalog = self._load_or_extract_claims(artifact_store, patent_doc)
        all_chunks = self._load_or_chunk_documents(artifact_store, patent_record, product_record, patent_doc, product_doc)
        product_chunks = [chunk for chunk in all_chunks if chunk.document_type == "product"]
        product_vectors = self.embedding_service.embed_texts([chunk.content for chunk in product_chunks])
        retriever = HybridRetriever(self.settings, self.embedding_service, bundle_id, product_chunks, product_vectors)
        if force_reanalyze:
            retriever.clear_cache()
        claim_matches = self._load_or_match_claims(artifact_store, claim_catalog, retriever)
        analysis_paragraphs, analysis_debug = self._load_or_generate_analysis(
            artifact_store,
            patent_doc,
            product_doc,
            claim_matches,
        )
        stage_timings["patent_analysis_seconds"] = round(time.perf_counter() - start, 3)
        tracker.complete("patent_analysis", items_total=len(claim_catalog), message="Draft analysis prepared.")

        tracker.start("statement_extraction", "Breaking the analysis into atomic statements.")
        start = time.perf_counter()
        statements = self._load_or_extract_statements(artifact_store, analysis_paragraphs)
        stage_timings["statement_extraction_seconds"] = round(time.perf_counter() - start, 3)
        tracker.complete("statement_extraction", items_total=len(statements), message="Atomic statements extracted.")

        tracker.start("hybrid_retrieval", "Running BM25 and dense retrieval over product evidence.", items_total=len(statements))
        tracker.complete("hybrid_retrieval", items_total=len(statements), message="Hybrid retrieval prepared.")

        tracker.start("cross_encoder_reranking", "Re-ranking retrieved evidence for precision.", items_total=len(statements))
        tracker.complete("cross_encoder_reranking", items_total=len(statements), message="Cross-encoder reranking ready.")

        tracker.start("evidence_validation", "Validating statements in parallel.", items_total=len(statements))
        validations = self._validate_statements(
            statements=statements,
            claim_catalog=claim_catalog,
            retriever=retriever,
            tracker=tracker,
        )
        tracker.complete("evidence_validation", items_total=len(validations), message="Statement validation complete.")
        tracker.start("contradiction_detection", "Scanning the retained evidence for conflicting passages.", items_total=len(validations))
        tracker.complete("contradiction_detection", items_total=len(validations), message="Contradiction scan complete.")
        tracker.start("evidence_quality_scoring", "Turning measurable factors into attorney-facing evidence quality labels.", items_total=len(validations))
        tracker.complete("evidence_quality_scoring", items_total=len(validations), message="Evidence quality scores assigned.")

        tracker.start("review_queue", "Ranking review items by attorney risk.")
        review_queue = self.review_queue_service.build(validations)
        tracker.complete("review_queue", items_total=len(review_queue), message="Review queue prioritized.")

        tracker.start("evaluation", "Generating the intrinsic evaluation report.")
        metrics = self._metrics(validations, review_queue)
        evaluation = self.evaluation_service.build(validations, review_queue)
        tracker.complete("evaluation", items_total=len(validations), message="Evaluation report generated.")
        progress = tracker.snapshot()

        debug = {
            "timings": stage_timings,
            "analysis": analysis_debug,
            "claim_matches": claim_matches,
            "validation_traces": [
                {
                    "statement": item.text,
                    "claim_reference": item.claim_reference,
                    "status": item.status,
                    "evidence_quality": item.evidence_quality.label,
                    "supporting_scores": [round(match.reranker_score, 3) for match in item.evidence if match.stance == "supporting"],
                    "contradiction_scores": [round(match.reranker_score, 3) for match in item.evidence if match.stance == "contradicting"],
                }
                for item in validations
            ],
            "progress": jsonable(progress),
            "review_queue": [jsonable(item) for item in review_queue],
            "evaluation": jsonable(evaluation),
            "stage_artifact_path": str(artifact_store.path),
            "retrieval_cache_path": str(retriever.cache.path),
            "modes": {
                "analysis": "mock" if self.use_mock else "openai",
                "embeddings": "mock" if self.use_mock else "openai",
                "vector_index": "faiss" if faiss else "numpy",
                "retrieval": "hybrid-bm25-dense-rrf-cross-encoder",
            },
        }

        self._persist_results(
            bundle=bundle,
            documents=documents,
            chunks=all_chunks,
            validations=validations,
            analysis_paragraphs=analysis_paragraphs,
            metrics=metrics,
            evaluation=evaluation,
            progress=progress,
            review_queue=review_queue,
            debug=debug,
            artifact_store=artifact_store,
            claim_catalog=claim_catalog,
        )
        return AnalysisArtifacts(
            analysis_paragraphs=analysis_paragraphs,
            validations=validations,
            metrics=metrics,
            evaluation=evaluation,
            progress=progress,
            review_queue=review_queue,
            debug=debug,
        )

    def export(self, bundle_id: str) -> Path:
        report = build_report_response(self.session, bundle_id)
        destination = self.settings.export_root / f"evidence-validation-{bundle_id}.pdf"
        exported = self.exporter.render_report(report, destination)
        bundle = self._get_bundle(bundle_id)
        bundle.export_path = str(exported)
        bundle.updated_at = utc_now()
        self.session.add(bundle)
        self.session.commit()
        return exported

    def _get_bundle(self, bundle_id: str) -> ReportBundle:
        bundle = self.session.get(ReportBundle, bundle_id)
        if not bundle:
            raise ValueError(f"Bundle {bundle_id} not found.")
        return bundle

    def _clear_analysis(self, bundle_id: str) -> None:
        statement_ids = self.session.exec(select(Statement.id).where(Statement.bundle_id == bundle_id)).all()
        if statement_ids:
            self.session.exec(delete(EvidenceLink).where(EvidenceLink.statement_id.in_(statement_ids)))
        self.session.exec(delete(Statement).where(Statement.bundle_id == bundle_id))
        self.session.exec(delete(TextChunk).where(TextChunk.bundle_id == bundle_id))
        self.session.commit()

    def _load_or_parse_documents(
        self,
        artifact_store: StageArtifactStore,
        patent_record: SourceDocument,
        product_record: SourceDocument,
    ) -> tuple[ParsedDocument, ParsedDocument]:
        cached = artifact_store.get("parsed_documents")
        if cached:
            patent_doc = ParsedDocument.model_validate(cached["patent"])
            product_doc = ParsedDocument.model_validate(cached["product"])
        else:
            patent_doc = self.parser.parse_file(Path(patent_record.file_path), "patent")
            product_doc = self.parser.parse_file(Path(product_record.file_path), "product")
            artifact_store.put(
                "parsed_documents",
                {"patent": jsonable(patent_doc), "product": jsonable(product_doc)},
            )

        patent_record.page_count = patent_doc.page_count
        patent_record.metadata_json = patent_doc.metadata
        product_record.page_count = product_doc.page_count
        product_record.metadata_json = product_doc.metadata
        self.session.add(patent_record)
        self.session.add(product_record)
        self.session.commit()
        return patent_doc, product_doc

    def _load_or_extract_claims(self, artifact_store: StageArtifactStore, patent_doc: ParsedDocument) -> list[ClaimRecord]:
        cached = artifact_store.get("claim_catalog")
        if cached:
            return [ClaimRecord.model_validate(item) for item in cached]
        claims = self._extract_claims(patent_doc)
        artifact_store.put("claim_catalog", [jsonable(item) for item in claims])
        return claims

    def _load_or_chunk_documents(
        self,
        artifact_store: StageArtifactStore,
        patent_record: SourceDocument,
        product_record: SourceDocument,
        patent_doc: ParsedDocument,
        product_doc: ParsedDocument,
    ) -> list[ChunkPayload]:
        cached = artifact_store.get("chunks")
        if cached:
            return [ChunkPayload.model_validate(item) for item in cached]

        chunks = self.chunker.chunk_document(patent_record.id, patent_doc) + self.chunker.chunk_document(product_record.id, product_doc)
        artifact_store.put("chunks", [jsonable(item) for item in chunks])
        return chunks

    def _load_or_match_claims(
        self,
        artifact_store: StageArtifactStore,
        claim_catalog: list[ClaimRecord],
        retriever: HybridRetriever,
    ) -> list[dict[str, Any]]:
        cached = artifact_store.get("claim_matches")
        if cached:
            return list(cached)

        matches = self._match_claims(claim_catalog, retriever)
        artifact_store.put("claim_matches", matches)
        return matches

    def _load_or_generate_analysis(
        self,
        artifact_store: StageArtifactStore,
        patent_doc: ParsedDocument,
        product_doc: ParsedDocument,
        claim_matches: list[dict[str, Any]],
    ) -> tuple[list[str], dict[str, Any]]:
        cached = artifact_store.get("analysis")
        if cached:
            return list(cached["paragraphs"]), dict(cached["debug"])

        paragraphs, debug = self.analysis_service.generate_analysis(patent_doc, product_doc, claim_matches)
        artifact_store.put("analysis", {"paragraphs": paragraphs, "debug": debug})
        return paragraphs, debug

    def _load_or_extract_statements(
        self,
        artifact_store: StageArtifactStore,
        analysis_paragraphs: list[str],
    ) -> list[dict[str, Any]]:
        cached = artifact_store.get("statements")
        if cached:
            return list(cached)
        statements = self.statement_extractor.extract(analysis_paragraphs)
        artifact_store.put("statements", statements)
        return statements

    def _extract_claims(self, patent_document: ParsedDocument) -> list[ClaimRecord]:
        claims: list[ClaimRecord] = []
        claim_pattern = re.compile(r"(?:^|\n)\s*(Claim\s+\d+)[\:\.-]?\s*(.+)")
        for page in patent_document.pages:
            for match in claim_pattern.finditer(page.text):
                claims.append(
                    ClaimRecord(
                        claim_reference=match.group(1).strip(),
                        text=match.group(2).strip(),
                        page_number=page.page_number,
                    )
                )

        if claims:
            return claims

        fallback_segments = [segment.strip() for segment in re.split(r"\n\s*\n", patent_document.full_text) if segment.strip()]
        for index, segment in enumerate(fallback_segments[:8], start=1):
            claims.append(
                ClaimRecord(
                    claim_reference=f"Claim {index}",
                    text=segment,
                    page_number=min(index, patent_document.page_count),
                )
            )
        return claims

    def _match_claims(self, claims: list[ClaimRecord], retriever: HybridRetriever) -> list[dict[str, Any]]:
        if not claims:
            return []

        claim_vectors = self.embedding_service.embed_texts([claim.text for claim in claims])
        matches: list[dict[str, Any]] = []
        scorer = EvidenceQualityScorer()
        for claim, vector in zip(claims, claim_vectors, strict=False):
            retrieved = retriever.search(claim.text, vector, claim.text, limit=2, candidate_limit=8, query_type="support")
            for match in retrieved:
                match.evidence_quality = scorer.score(claim.text, claim.text, match)
            matches.append(
                {
                    "claim_reference": claim.claim_reference,
                    "claim_text": claim.text,
                    "page_number": claim.page_number,
                    "top_score": round(retrieved[0].reranker_score, 3) if retrieved else 0.0,
                    "top_quality": retrieved[0].evidence_quality.label if retrieved and retrieved[0].evidence_quality else "Unsupported",
                    "matches": [
                        {
                            "document": match.chunk.document_name,
                            "page": match.chunk.page_number_start,
                            "score": round(match.reranker_score, 3),
                            "quality": match.evidence_quality.label if match.evidence_quality else "Unsupported",
                            "snippet": match.snippet,
                        }
                        for match in retrieved
                    ],
                }
            )
        return matches

    def _validate_statements(
        self,
        statements: list[dict[str, Any]],
        claim_catalog: list[ClaimRecord],
        retriever: HybridRetriever,
        tracker: ProgressTracker,
    ) -> list[ValidationBundle]:
        if not statements:
            return []

        claim_lookup = {claim.claim_reference: claim.text for claim in claim_catalog}
        support_queries = [statement["text"] for statement in statements]
        contradiction_queries = [
            self.contradiction_detector.build_query(statement["text"], self._claim_text_for_statement(statement["text"], claim_catalog))
            for statement in statements
        ]
        query_vectors = self.embedding_service.embed_texts(support_queries + contradiction_queries)
        support_vectors = query_vectors[: len(statements)]
        contradiction_vectors = query_vectors[len(statements) :]

        validations: list[ValidationBundle] = []
        completed = 0

        def worker(index: int) -> ValidationBundle:
            item = statements[index]
            statement_text = item["text"]
            claim_reference = self._match_claim_reference(statement_text, claim_catalog)
            claim_text = claim_lookup.get(claim_reference, statement_text)

            started = time.perf_counter()
            supporting = retriever.search(
                statement_text,
                support_vectors[index],
                claim_text,
                limit=4,
                candidate_limit=10,
                query_type="support",
            )
            contradiction_candidates = retriever.search(
                contradiction_queries[index],
                contradiction_vectors[index],
                claim_text,
                limit=4,
                candidate_limit=10,
                query_type="contradiction",
            )
            contradiction_candidates = self._merge_matches(supporting, contradiction_candidates)
            contradicting = self.contradiction_detector.filter_matches(statement_text, contradiction_candidates)
            supporting = [
                match
                for match in supporting
                if (match.chunk.document_id, match.chunk.chunk_index)
                not in {(candidate.chunk.document_id, candidate.chunk.chunk_index) for candidate in contradicting}
            ]
            decision = self.validator.validate(
                statement_text=statement_text,
                claim_reference=claim_reference,
                claim_text=claim_text,
                supporting=supporting,
                contradicting=contradicting,
                latency_ms=(time.perf_counter() - started) * 1000,
            )
            evidence = decision.supporting_evidence + decision.contradicting_evidence
            evidence.sort(
                key=lambda match: (
                    1 if match.stance == "supporting" else 0,
                    match.evidence_quality.score if match.evidence_quality else 0,
                    match.reranker_score,
                ),
                reverse=True,
            )
            return ValidationBundle(
                paragraph_index=item["paragraph_index"],
                sentence_index=item["sentence_index"],
                text=statement_text,
                claim_reference=claim_reference,
                status=decision.status,
                reasoning=decision.reasoning,
                evidence_summary=decision.evidence_summary,
                evidence=evidence,
                evidence_quality=decision.evidence_quality,
                review_reason=decision.review_reason,
                contradiction_summary=decision.contradiction_summary,
                source_diversity=decision.source_diversity,
                validation_latency_ms=decision.validation_latency_ms,
            )

        with ThreadPoolExecutor(max_workers=min(8, max(len(statements), 1))) as executor:
            futures = {executor.submit(worker, index): index for index in range(len(statements))}
            for future in as_completed(futures):
                validations.append(future.result())
                completed += 1
                if completed == len(statements) or completed % 2 == 0:
                    tracker.advance(
                        "evidence_validation",
                        items_completed=completed,
                        items_total=len(statements),
                        message=f"Validated {completed} of {len(statements)} statements.",
                    )

        validations.sort(key=lambda item: (item.paragraph_index, item.sentence_index))
        return validations

    def _merge_matches(self, primary: list[EvidenceMatch], secondary: list[EvidenceMatch]) -> list[EvidenceMatch]:
        merged: dict[tuple[str, int], EvidenceMatch] = {}
        for match in primary + secondary:
            key = (match.chunk.document_id, match.chunk.chunk_index)
            existing = merged.get(key)
            if not existing or match.reranker_score > existing.reranker_score:
                merged[key] = match
        return list(merged.values())

    def _claim_text_for_statement(self, statement_text: str, claim_catalog: list[ClaimRecord]) -> str:
        reference = self._match_claim_reference(statement_text, claim_catalog)
        for claim in claim_catalog:
            if claim.claim_reference == reference:
                return claim.text
        return statement_text

    def _match_claim_reference(self, statement_text: str, claim_catalog: list[ClaimRecord]) -> str:
        explicit = re.search(r"(Claim\s+\d+)", statement_text, flags=re.IGNORECASE)
        if explicit:
            return explicit.group(1).title()

        statement_terms = Counter(self._keywords(statement_text))
        best_claim = "Claim Review"
        best_score = -1.0
        for claim in claim_catalog:
            claim_terms = Counter(self._keywords(claim.text))
            overlap = sum((statement_terms & claim_terms).values())
            score = overlap / max(len(statement_terms), 1)
            if score > best_score:
                best_score = score
                best_claim = claim.claim_reference
        return best_claim

    def _metrics(
        self,
        validations: list[ValidationBundle],
        review_queue: list[ReviewQueueItem] | None = None,
    ) -> MetricsResponse:
        total = len(validations)
        supported = sum(1 for item in validations if item.status == "Supported")
        weak = sum(1 for item in validations if item.status == "Weak Evidence")
        unsupported = sum(1 for item in validations if item.status == "Unsupported")
        conflicting = sum(1 for item in validations if item.status == "Conflicting")
        review = len(review_queue) if review_queue is not None else sum(1 for item in validations if item.status != "Supported")
        low_diversity = sum(1 for item in validations if item.source_diversity < 2 and item.evidence)

        quality_breakdown = {"strong": 0, "moderate": 0, "weak": 0, "unsupported": 0}
        total_coverage = 0.0
        total_latency = 0.0
        for validation in validations:
            quality_breakdown[validation.evidence_quality.label.lower()] += 1
            total_coverage += validation.evidence_quality.factors.get("claim_coverage", 0)
            total_latency += validation.validation_latency_ms

        average_coverage = round((total_coverage / total) * 100, 1) if total else 0
        average_latency = round(total_latency / total, 1) if total else 0
        high_risk_items = sum(1 for item in (review_queue or []) if item.risk_level in {"Critical", "High"})

        return MetricsResponse(
            evidence_coverage=average_coverage,
            supported_statements=supported,
            weak_statements=weak,
            unsupported_statements=unsupported,
            conflicting_statements=conflicting,
            claims_requiring_review=review,
            total_statements=total,
            high_risk_items=high_risk_items,
            low_source_diversity_statements=low_diversity,
            average_validation_latency_ms=average_latency,
            evidence_quality=quality_breakdown,
        )

    def _persist_results(
        self,
        bundle: ReportBundle,
        documents: list[SourceDocument],
        chunks: list[ChunkPayload],
        validations: list[ValidationBundle],
        analysis_paragraphs: list[str],
        metrics: MetricsResponse,
        evaluation: EvaluationResponse,
        progress: ProgressResponse,
        review_queue: list[ReviewQueueItem],
        debug: dict[str, Any],
        artifact_store: StageArtifactStore,
        claim_catalog: list[ClaimRecord],
    ) -> None:
        self._clear_analysis(bundle.id)

        chunk_rows: list[TextChunk] = []
        chunk_id_map: dict[tuple[str, int], str] = {}
        for chunk in chunks:
            row = TextChunk(
                bundle_id=bundle.id,
                document_id=chunk.document_id,
                chunk_index=chunk.chunk_index,
                page_number_start=chunk.page_number_start,
                page_number_end=chunk.page_number_end,
                content=chunk.content,
                metadata_json=chunk.metadata,
            )
            chunk_rows.append(row)
            self.session.add(row)
            self.session.flush()
            chunk_id_map[(chunk.document_id, chunk.chunk_index)] = row.id

        review_lookup = {
            (item.claim_reference, item.statement): item
            for item in review_queue
        }
        statement_artifacts: list[dict[str, Any]] = []
        for validation in validations:
            statement_row = Statement(
                bundle_id=bundle.id,
                paragraph_index=validation.paragraph_index,
                sentence_index=validation.sentence_index,
                text=validation.text,
                claim_reference=validation.claim_reference,
                status=validation.status,
                reasoning=validation.reasoning,
                evidence_summary=validation.evidence_summary,
            )
            self.session.add(statement_row)
            self.session.flush()

            review_item = review_lookup.get((validation.claim_reference, validation.text))
            statement_artifacts.append(
                {
                    "paragraph_index": validation.paragraph_index,
                    "sentence_index": validation.sentence_index,
                    "text": validation.text,
                    "claim_reference": validation.claim_reference,
                    "evidence_quality": jsonable(validation.evidence_quality),
                    "review_reason": validation.review_reason,
                    "contradiction_summary": validation.contradiction_summary,
                    "source_diversity": validation.source_diversity,
                    "validation_latency_ms": validation.validation_latency_ms,
                    "review_priority": review_item.priority if review_item else None,
                    "risk_level": review_item.risk_level if review_item else None,
                }
            )

            for rank, evidence in enumerate(validation.evidence, start=1):
                metadata = {
                    "document_type": evidence.chunk.document_type,
                    "page_end": evidence.chunk.page_number_end,
                    "bm25_score": round(evidence.bm25_score, 4),
                    "dense_score": round(evidence.dense_score, 4),
                    "rrf_score": round(evidence.rrf_score, 4),
                    "reranker_score": round(evidence.reranker_score, 4),
                    "retrieval_agreement": evidence.retrieval_agreement,
                    "query_type": evidence.query_type,
                    "stance": evidence.stance,
                    "source_authority": round(evidence.source_authority, 4),
                    "evidence_quality": jsonable(evidence.evidence_quality)
                    if evidence.evidence_quality is not None
                    else {"label": "Unsupported", "score": 0, "factors": {}},
                }
                self.session.add(
                    EvidenceLink(
                        statement_id=statement_row.id,
                        chunk_id=chunk_id_map[(evidence.chunk.document_id, evidence.chunk.chunk_index)],
                        rank=rank,
                        source_document=evidence.chunk.document_name,
                        page_number=evidence.chunk.page_number_start,
                        similarity_score=evidence.reranker_score,
                        snippet=evidence.snippet,
                        assessment=evidence.stance,
                        insufficiency_reason=(
                            None
                            if validation.status == "Supported"
                            else self.validator._insufficiency_reasons(validation.text, [evidence])[0]
                        ),
                        metadata_json=metadata,
                    )
                )

        bundle.status = "completed"
        bundle.updated_at = utc_now()
        bundle.analysis_markdown = "\n\n".join(analysis_paragraphs)
        bundle.analysis_json = {
            "paragraphs": analysis_paragraphs,
            "statement_artifacts": statement_artifacts,
            "review_queue": [jsonable(item) for item in review_queue],
            "evaluation": jsonable(evaluation),
            "progress": jsonable(progress),
            "claim_catalog": [jsonable(item) for item in claim_catalog],
            "artifact_cache_path": str(artifact_store.path),
        }
        bundle.coverage_json = metrics.model_dump()
        bundle.debug_json = debug
        bundle.error_message = None
        self.session.add(bundle)
        for document in documents:
            self.session.add(document)
        self.session.commit()

    def _keywords(self, text: str) -> list[str]:
        return [token for token in re.findall(r"[a-zA-Z0-9]+", text.lower()) if token not in STOPWORDS]


def sha256_for_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while True:
            chunk = file.read(8192)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def priority_for_status(status: str) -> int:
    return STATUS_PRIORITY.get(status, 99)


def build_report_response(session: Session, bundle_id: str) -> ReportResponse:
    bundle = session.get(ReportBundle, bundle_id)
    if not bundle:
        raise ValueError(f"Report bundle {bundle_id} not found.")

    documents = session.exec(select(SourceDocument).where(SourceDocument.bundle_id == bundle_id)).all()
    statements = session.exec(
        select(Statement)
        .where(Statement.bundle_id == bundle_id)
        .order_by(Statement.paragraph_index, Statement.sentence_index)
    ).all()

    evidence_by_statement: dict[str, list[EvidenceLink]] = {}
    if statements:
        evidence_rows = session.exec(
            select(EvidenceLink).where(EvidenceLink.statement_id.in_([statement.id for statement in statements]))
        ).all()
        for evidence in sorted(evidence_rows, key=lambda row: row.rank):
            evidence_by_statement.setdefault(evidence.statement_id, []).append(evidence)

    analysis_payload = bundle.analysis_json or {}
    statement_artifacts = {
        (artifact["paragraph_index"], artifact["sentence_index"]): artifact
        for artifact in analysis_payload.get("statement_artifacts", [])
    }
    review_snapshot = analysis_payload.get("review_queue", [])
    review_snapshot_by_key = {
        (item["claim_reference"], item["statement"]): item
        for item in review_snapshot
    }

    statement_models = []
    review_queue: list[ReviewQueueItem] = []
    for statement in statements:
        artifact = statement_artifacts.get((statement.paragraph_index, statement.sentence_index), {})
        evidence_rows = evidence_by_statement.get(statement.id, [])
        evidence_models = []
        supporting_evidence = []
        contradicting_evidence = []
        for evidence in evidence_rows:
            metadata = evidence.metadata_json or {}
            quality = metadata.get("evidence_quality") or {"label": "Unsupported", "score": 0}
            payload = {
                "id": evidence.id,
                "rank": evidence.rank,
                "source_document": evidence.source_document,
                "page_number": evidence.page_number,
                "similarity_score": evidence.similarity_score,
                "snippet": evidence.snippet,
                "assessment": evidence.assessment,
                "insufficiency_reason": evidence.insufficiency_reason,
                "stance": metadata.get("stance", "candidate"),
                "evidence_quality": quality.get("label", "Unsupported"),
                "evidence_quality_score": quality.get("score", 0),
                "metadata": metadata,
            }
            evidence_models.append(payload)
            if payload["stance"] == "supporting":
                supporting_evidence.append(payload)
            elif payload["stance"] == "contradicting":
                contradicting_evidence.append(payload)

        statement_models.append(
            {
                "id": statement.id,
                "paragraph_index": statement.paragraph_index,
                "sentence_index": statement.sentence_index,
                "text": statement.text,
                "claim_reference": statement.claim_reference,
                "status": statement.status,
                "reasoning": statement.reasoning,
                "evidence_summary": statement.evidence_summary,
                "evidence_quality": (artifact.get("evidence_quality") or {}).get("label", "Unsupported"),
                "evidence_quality_score": (artifact.get("evidence_quality") or {}).get("score", 0),
                "quality_factors": (artifact.get("evidence_quality") or {}).get("factors", {}),
                "review_reason": artifact.get("review_reason"),
                "contradiction_summary": artifact.get("contradiction_summary"),
                "validation_latency_ms": artifact.get("validation_latency_ms", 0),
                "source_diversity": artifact.get("source_diversity", 0),
                "evidence": evidence_models,
                "supporting_evidence": supporting_evidence,
                "contradicting_evidence": contradicting_evidence,
            }
        )

        review_data = review_snapshot_by_key.get((statement.claim_reference or "Claim Review", statement.text))
        should_surface = bool(review_data) or statement.status != "Supported"
        if should_surface:
            review_queue.append(
                ReviewQueueItem(
                    statement_id=statement.id,
                    claim_reference=statement.claim_reference or "Claim Review",
                    status=statement.status,
                    statement=statement.text,
                    priority=(review_data or {}).get("priority", priority_for_status(statement.status)),
                    reason=(review_data or {}).get("reason", statement.reasoning or "Attorney review recommended."),
                    evidence_quality=(review_data or {}).get("evidence_quality", (artifact.get("evidence_quality") or {}).get("label", "Unsupported")),
                    risk_level=(review_data or {}).get("risk_level", "Low"),
                    source_diversity=(review_data or {}).get("source_diversity", artifact.get("source_diversity", 0)),
                )
            )

    review_queue.sort(key=lambda item: item.priority)
    metrics_data = bundle.coverage_json or MetricsResponse().model_dump()
    analysis_paragraphs = analysis_payload.get("paragraphs", [])
    evaluation_data = analysis_payload.get("evaluation", {})
    progress_data = analysis_payload.get("progress") or (bundle.debug_json or {}).get("progress", {})

    return ReportResponse(
        id=bundle.id,
        status=bundle.status,
        created_at=bundle.created_at,
        updated_at=bundle.updated_at,
        analysis_paragraphs=analysis_paragraphs,
        documents=[
            {
                "id": document.id,
                "document_type": document.document_type,
                "file_name": document.file_name,
                "mime_type": document.mime_type,
                "page_count": document.page_count,
                "download_url": f"/documents/{document.id}/file",
                "metadata": document.metadata_json or {},
            }
            for document in documents
        ],
        metrics=MetricsResponse.model_validate(metrics_data),
        evaluation=EvaluationResponse.model_validate(evaluation_data or {}),
        progress=ProgressResponse.model_validate(progress_data or {}),
        review_queue=review_queue,
        statements=statement_models,
        export_path=f"/report/{bundle.id}/export" if bundle.status == "completed" else None,
        error_message=bundle.error_message,
    )
