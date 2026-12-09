"""Document parser + chunking (M3.1 RED)."""

import pytest
from retailops.rag.chunking import chunk_sections
from retailops.rag.parser import InvalidDocumentError, parse_document


def test_parse_splits_headings_and_anchors() -> None:
    text = "# Title\nIntro line.\n## Rules\nRule one.\n## Limits\nRule two.\n"
    doc = parse_document(text.encode())
    assert doc.title == "Title"
    headings = [s.heading_path for s in doc.sections]
    assert headings == ["Title", "Title > Rules", "Title > Limits"]
    assert doc.sections[1].anchor.startswith("L")


def test_parse_rejects_invalid_utf8() -> None:
    with pytest.raises(InvalidDocumentError):
        parse_document(b"\xff\xfe invalid \x80")


def test_parse_rejects_oversized_and_empty() -> None:
    with pytest.raises(InvalidDocumentError):
        parse_document(b"x" * (2 * 1024 * 1024 + 1))
    with pytest.raises(InvalidDocumentError):
        parse_document(b"   \n\n")


def test_chunking_overlap_and_heading_paths() -> None:
    body = " ".join(f"word{i}" for i in range(800))
    text = f"# Policy\n## Rules\n{body}\n"
    doc = parse_document(text.encode())
    chunks = chunk_sections(doc.sections)
    assert len(chunks) >= 3
    assert all(c.heading_path == "Policy > Rules" for c in chunks)
    # Overlap: chunk 1 starts 50 words before chunk 0 ends (word300..word349 shared).
    assert chunks[1].text.split()[:5] == chunks[0].text.split()[300:305]
    assert chunks[0].text.split()[300:305] == chunks[1].text.split()[:5]


def test_chunking_short_sections_not_merged_across_headings() -> None:
    doc = parse_document(b"# T\n## A\nalpha\n## B\nbeta\n")
    chunks = chunk_sections(doc.sections)
    # The bare "# T" heading has no body lines, so its empty section is dropped.
    assert [c.heading_path for c in chunks] == ["T > A", "T > B"]
