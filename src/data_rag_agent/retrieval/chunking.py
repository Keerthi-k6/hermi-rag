"""Split Markdown documents into overlapping, heading-aware chunks.

Sizes are in words: runs of non-whitespace characters, including those inside code blocks. Every chunk is
an exact slice of its section, so the original formatting is kept. Overlap never crosses a heading.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..models import Chunk, Document

SECTION_SEPARATOR = " > "

_HEADING = re.compile(r" {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})(.*)$")
_WORD = re.compile(r"\S+")
_NON_BLANK_LINE = re.compile(r"[^\n]*\S[^\n]*")


class ChunkingConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    size_words: int = Field(default=200, ge=1)
    overlap_words: int = Field(default=40, ge=0)

    @model_validator(mode="after")
    def _overlap_below_size(self) -> ChunkingConfig:
        if self.overlap_words >= self.size_words:
            raise ValueError("overlap_words must be smaller than size_words")
        return self


@dataclass(frozen=True)
class _Span:
    """A slice of the document that chunking treats as indivisible."""

    start: int
    end: int
    words: int


@dataclass
class _Section:
    path: str
    start: int
    end: int
    fences: list[tuple[int, int]] = field(default_factory=list)


def chunk_document(document: Document, config: ChunkingConfig | None = None) -> list[Chunk]:
    """Chunk one document. Sections without body text produce no chunk."""
    config = config or ChunkingConfig()
    slices = [
        (section.path, document.text[start:end])
        for section in _sections(document.text)
        for start, end in _pack(_spans(document.text, section, config.size_words), config)
    ]
    return [
        Chunk(
            id=f"{document.id}:{position}",
            doc_id=document.id,
            title=document.title,
            section=path,
            text=text,
            position=position,
            tags=document.tags,
            source_path=document.source_path,
        )
        for position, (path, text) in enumerate(slices)
    ]


def chunk_documents(documents: Iterable[Document], config: ChunkingConfig | None = None) -> list[Chunk]:
    return [chunk for document in documents for chunk in chunk_document(document, config)]


def searchable_text(chunk: Chunk) -> str:
    """Text to index and rerank: the body plus the title and headings that give it context."""
    return "\n".join(part for part in (chunk.title, chunk.section, chunk.text) if part)


def _sections(text: str) -> list[_Section]:
    sections = [_Section(path="", start=0, end=0)]
    headings: list[tuple[int, str]] = []
    fence: str | None = None
    offset = 0
    for line in text.splitlines(keepends=True):
        start, offset = offset, offset + len(line)
        content = line.rstrip()
        if fence is not None:
            sections[-1].fences[-1] = (sections[-1].fences[-1][0], start + len(content))
            if _closes(content, fence):
                fence = None
        elif opened := _opening_fence(content):
            fence = opened
            sections[-1].fences.append((start, start + len(content)))
        elif heading := _HEADING.match(content):
            level = len(heading.group(1))
            headings = [item for item in headings if item[0] < level] + [(level, heading.group(2))]
            path = SECTION_SEPARATOR.join(title for _, title in headings)
            sections.append(_Section(path=path, start=offset, end=offset))
        sections[-1].end = offset
    return sections


def _opening_fence(line: str) -> str | None:
    match = _FENCE.match(line)
    # A backtick in the info string means inline code such as ```x```, not a fence.
    if match is None or (match.group(1)[0] == "`" and "`" in match.group(2)):
        return None
    return match.group(1)


def _closes(line: str, fence: str) -> bool:
    stripped = line.strip()
    return len(stripped) >= len(fence) and set(stripped) == {fence[0]}


def _spans(text: str, section: _Section, size: int) -> Iterator[_Span]:
    cursor = section.start
    for start, end in section.fences:
        yield from _word_spans(text, cursor, start)
        yield from _code_spans(text, start, end, size)
        cursor = end
    yield from _word_spans(text, cursor, section.end)


def _word_spans(text: str, start: int, end: int) -> Iterator[_Span]:
    for match in _WORD.finditer(text, start, end):
        yield _Span(match.start(), match.end(), 1)


def _code_spans(text: str, start: int, end: int, size: int) -> Iterator[_Span]:
    """Keep a block whole if it fits, else split it by line, and by word for a line that is too long."""
    words = len(text[start:end].split())
    if words <= size:
        yield _Span(start, end, words)
        return
    for line in _NON_BLANK_LINE.finditer(text, start, end):
        line_words = len(line.group().split())
        if line_words <= size:
            yield _Span(line.start(), line.end(), line_words)
        else:
            yield from _word_spans(text, line.start(), line.end())


def _pack(spans: Iterable[_Span], config: ChunkingConfig) -> Iterator[tuple[int, int]]:
    current: list[_Span] = []
    for span in spans:
        if current and _words(current) + span.words > config.size_words:
            yield current[0].start, current[-1].end
            # The overlap shrinks further when the next span is a large code block.
            current = _tail(current, min(config.overlap_words, config.size_words - span.words))
        current.append(span)
    if current:
        yield current[0].start, current[-1].end


def _tail(spans: list[_Span], max_words: int) -> list[_Span]:
    first = len(spans)
    words = 0
    while first > 0 and words + spans[first - 1].words <= max_words:
        first -= 1
        words += spans[first].words
    return spans[first:]


def _words(spans: list[_Span]) -> int:
    return sum(span.words for span in spans)
