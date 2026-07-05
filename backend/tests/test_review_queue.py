from app.services.pipeline import (
    ChunkPayload,
    ContradictionDetector,
    EvidenceMatch,
    EvidenceQualityPayload,
    ReviewQueueService,
    ValidationBundle,
)


def test_contradiction_detector_flags_manual_static_evidence():
    detector = ContradictionDetector()
    matches = [
        EvidenceMatch(
            chunk=ChunkPayload(
                content="Administrators must manually rotate static signing keys during maintenance windows.",
                document_id="doc-1",
                document_name="product.md",
                document_type="product",
                chunk_index=0,
                page_number_start=3,
                page_number_end=3,
            ),
            similarity_score=0.72,
            snippet="Administrators must manually rotate static signing keys during maintenance windows.",
            reranker_score=0.72,
        )
    ]

    contradictory = detector.filter_matches(
        "The service automatically rotates signing keys every 24 hours.",
        matches,
    )

    assert len(contradictory) == 1
    assert contradictory[0].stance == "contradicting"


def test_review_queue_prioritizes_conflicts_before_other_review_items():
    queue_service = ReviewQueueService()
    validations = [
        ValidationBundle(
            paragraph_index=0,
            sentence_index=0,
            text="Claim 1 is supported by two consistent passages.",
            claim_reference="Claim 1",
            status="Supported",
            reasoning="",
            evidence_summary="",
            evidence_quality=EvidenceQualityPayload(label="Strong", score=0.91, factors={"claim_coverage": 0.8}),
            review_reason="Attorney review is optional.",
            source_diversity=3,
            evidence=[],
        ),
        ValidationBundle(
            paragraph_index=0,
            sentence_index=1,
            text="Claim 2 is unsupported by the product documentation.",
            claim_reference="Claim 2",
            status="Unsupported",
            reasoning="",
            evidence_summary="",
            evidence_quality=EvidenceQualityPayload(label="Unsupported", score=0.2, factors={"claim_coverage": 0.1}),
            review_reason="Attorney attention required because the statement lacks explicit documentary support.",
            source_diversity=0,
            evidence=[],
        ),
        ValidationBundle(
            paragraph_index=0,
            sentence_index=2,
            text="Claim 3 has both supporting and contradicting evidence.",
            claim_reference="Claim 3",
            status="Conflicting",
            reasoning="",
            evidence_summary="",
            evidence_quality=EvidenceQualityPayload(label="Moderate", score=0.69, factors={"claim_coverage": 0.7}),
            review_reason="Attorney attention required because the retrieved record contains both supporting and contradicting passages.",
            contradiction_summary="Two passages materially disagree.",
            source_diversity=2,
            evidence=[],
        ),
        ValidationBundle(
            paragraph_index=0,
            sentence_index=3,
            text="Claim 4 depends on one narrow passage.",
            claim_reference="Claim 4",
            status="Supported",
            reasoning="",
            evidence_summary="",
            evidence_quality=EvidenceQualityPayload(label="Moderate", score=0.66, factors={"claim_coverage": 0.6}),
            review_reason="Attorney attention recommended because the conclusion depends on a narrow slice of evidence with low source diversity.",
            source_diversity=1,
            evidence=[
                EvidenceMatch(
                    chunk=ChunkPayload(
                        content="Single supporting passage.",
                        document_id="doc-2",
                        document_name="product.md",
                        document_type="product",
                        chunk_index=1,
                        page_number_start=5,
                        page_number_end=5,
                    ),
                    similarity_score=0.61,
                    snippet="Single supporting passage.",
                    stance="supporting",
                )
            ],
        ),
    ]

    queue = queue_service.build(validations)

    assert [item.claim_reference for item in queue] == ["Claim 3", "Claim 2", "Claim 4"]
    assert queue[0].risk_level == "Critical"
