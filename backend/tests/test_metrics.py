from app.services.pipeline import EvidenceValidationPipeline, ValidationBundle


def test_metrics_calculation_counts_review_items():
    pipeline = EvidenceValidationPipeline.__new__(EvidenceValidationPipeline)
    validations = [
        ValidationBundle(
            paragraph_index=0,
            sentence_index=0,
            text="Claim 1 is supported.",
            claim_reference="Claim 1",
            status="Supported",
            reasoning="",
            evidence_summary="",
            evidence=[],
        ),
        ValidationBundle(
            paragraph_index=0,
            sentence_index=1,
            text="Claim 2 is weak.",
            claim_reference="Claim 2",
            status="Weak Evidence",
            reasoning="",
            evidence_summary="",
            evidence=[],
        ),
        ValidationBundle(
            paragraph_index=1,
            sentence_index=0,
            text="Claim 3 conflicts.",
            claim_reference="Claim 3",
            status="Conflicting",
            reasoning="",
            evidence_summary="",
            evidence=[],
        ),
    ]

    metrics = EvidenceValidationPipeline._metrics(pipeline, validations)

    assert metrics.total_statements == 3
    assert metrics.supported_statements == 1
    assert metrics.weak_statements == 1
    assert metrics.conflicting_statements == 1
    assert metrics.claims_requiring_review == 2
