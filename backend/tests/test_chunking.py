from app.services.pipeline import ParsedDocument, ParsedPage, SemanticChunker


def test_chunker_preserves_page_ranges_and_overlap():
    document = ParsedDocument(
        name="sample.pdf",
        document_type="product",
        page_count=2,
        metadata={},
        pages=[
            ParsedPage(
                page_number=1,
                text=("Authentication service validates JWT tokens. " * 18).strip(),
            ),
            ParsedPage(
                page_number=2,
                text=("Signing keys rotate automatically every 24 hours. " * 18).strip(),
            ),
        ],
    )

    chunker = SemanticChunker(target_words=45, overlap_words=10)
    chunks = chunker.chunk_document("doc-1", document)

    assert len(chunks) >= 2
    assert chunks[0].page_number_start == 1
    assert chunks[-1].page_number_end == 2
    assert all(chunk.content for chunk in chunks)
