"""Heading-aware chunking: ~350 words per chunk, 50-word overlap, no merging
across headings (RAG-SPECIFICATION default; tuned against evaluation in M5)."""

from dataclasses import dataclass

from retailops.rag.parser import ParsedSection

MAX_CHUNK_WORDS = 350
OVERLAP_WORDS = 50


@dataclass(frozen=True, slots=True)
class DocumentChunk:
    heading_path: str
    anchor: str
    text: str
    token_estimate: int


def chunk_sections(
    sections: tuple[ParsedSection, ...] | list[ParsedSection],
    *,
    max_words: int = MAX_CHUNK_WORDS,
    overlap_words: int = OVERLAP_WORDS,
) -> list[DocumentChunk]:
    if max_words <= overlap_words:
        raise ValueError("max_words must exceed overlap_words")
    chunks: list[DocumentChunk] = []
    stride = max_words - overlap_words
    for section in sections:
        words = section.text.split()
        if len(words) <= max_words:
            chunks.append(
                DocumentChunk(
                    heading_path=section.heading_path,
                    anchor=section.anchor,
                    text=section.text,
                    token_estimate=len(words),
                )
            )
            continue
        for start in range(0, len(words), stride):
            window = words[start : start + max_words]
            chunks.append(
                DocumentChunk(
                    heading_path=section.heading_path,
                    anchor=section.anchor,
                    text=" ".join(window),
                    token_estimate=len(window),
                )
            )
            if start + max_words >= len(words):
                break
    return chunks
