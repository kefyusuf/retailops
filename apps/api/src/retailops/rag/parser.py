"""Bounded Markdown/text parser: UTF-8 only, heading-aware, size-limited."""

import re
from dataclasses import dataclass

MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


class InvalidDocumentError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ParsedSection:
    heading_path: str
    text: str
    anchor: str
    start_line: int


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    title: str
    sections: tuple[ParsedSection, ...]


def parse_document(data: bytes) -> ParsedDocument:
    if len(data) > MAX_DOCUMENT_BYTES:
        raise InvalidDocumentError(f"document exceeds {MAX_DOCUMENT_BYTES} byte limit")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidDocumentError("document is not valid UTF-8") from exc
    if "\x00" in text:
        raise InvalidDocumentError("document contains NUL bytes")
    if not text.strip():
        raise InvalidDocumentError("document is empty")

    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    title = ""
    path_parts: list[str] = []
    sections: list[ParsedSection] = []
    current_heading = ""
    current_start = 1
    current_lines: list[str] = []

    def flush(end_line: int) -> None:
        body = "\n".join(current_lines).strip()
        if body:
            sections.append(
                ParsedSection(
                    heading_path=current_heading,
                    text=body,
                    anchor=f"L{current_start}-L{end_line}",
                    start_line=current_start,
                )
            )

    for index, line in enumerate(lines, start=1):
        match = _HEADING_RE.match(line)
        if match:
            flush(index - 1)
            level = len(match.group(1))
            heading = match.group(2).strip()
            if level == 1 and not title:
                title = heading
            path_parts = path_parts[: level - 1] + [heading]
            current_heading = " > ".join(path_parts)
            current_start = index
            current_lines = []
        else:
            current_lines.append(line)
    flush(len(lines))

    if not sections:
        raise InvalidDocumentError("document has no content sections")
    return ParsedDocument(title=title or "Untitled", sections=tuple(sections))
