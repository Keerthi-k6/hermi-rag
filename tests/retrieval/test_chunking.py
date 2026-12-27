import pytest
from pydantic import ValidationError

from data_rag_agent.models import Chunk, Document
from data_rag_agent.retrieval import ChunkingConfig, chunk_document, chunk_documents


def chunk(text: str, size: int = 10, overlap: int = 0) -> list[Chunk]:
    document = Document(id="doc", title="Title", text=text, tags=("t",), source_path="doc.md")
    return chunk_document(document, ChunkingConfig(size_words=size, overlap_words=overlap))


def words(start: int, stop: int) -> str:
    return " ".join(f"w{number}" for number in range(start, stop))


@pytest.mark.parametrize("text", ["", "  \n\n ", "# Only a heading"])
def test_no_body_gives_no_chunks(text: str) -> None:
    assert chunk(text) == []


def test_no_headings_keeps_formatting_and_metadata() -> None:
    [only] = chunk("one two\n\n- three\n- four")
    assert only == Chunk(
        id="doc:0",
        doc_id="doc",
        title="Title",
        section="",
        text="one two\n\n- three\n- four",
        position=0,
        tags=("t",),
        source_path="doc.md",
    )


def test_section_holds_heading_path() -> None:
    text = "intro\n# A\na\n## B ##\nb\n### C\nc\n## D\nd\n# E\ne"
    assert [(c.section, c.text) for c in chunk(text)] == [
        ("", "intro"),
        ("A", "a"),
        ("A > B", "b"),
        ("A > B > C", "c"),
        ("A > D", "d"),
        ("E", "e"),
    ]


def test_overlap_repeats_trailing_words() -> None:
    chunks = chunk(words(0, 10), size=4, overlap=1)
    assert [c.text for c in chunks] == ["w0 w1 w2 w3", "w3 w4 w5 w6", "w6 w7 w8 w9"]
    assert [c.id for c in chunks] == ["doc:0", "doc:1", "doc:2"]


def test_overlap_does_not_cross_headings() -> None:
    chunks = chunk("# A\n" + words(0, 4) + "\n# B\n" + words(4, 6), size=4, overlap=2)
    assert [c.text for c in chunks] == ["w0 w1 w2 w3", "w4 w5"]


def test_code_block_that_fits_moves_whole_to_next_chunk() -> None:
    block = "```sql\nSELECT a\n\nFROM t\n```"
    chunks = chunk(f"{words(0, 7)}\n\n{block}\n\nafter", size=8, overlap=3)
    assert [c.text for c in chunks] == [words(0, 7), f"w5 w6\n\n{block}", "after"]


def test_oversized_code_block_splits_on_lines() -> None:
    block = "```python\n" + "\n".join(f"    x{i} = {i}" for i in range(6)) + "\n```"
    chunks = chunk(f"before\n\n{block}\n\nafter", size=7)
    assert "\n".join(c.text for c in chunks).replace("\n\n", "\n") == f"before\n{block}\nafter"
    assert all(len(c.text.split()) <= 7 for c in chunks)
    assert len(chunks) > 1


def test_oversized_code_line_splits_on_words() -> None:
    chunks = chunk(f"```\n{words(0, 9)}\n```", size=4)
    assert all(len(c.text.split()) <= 4 for c in chunks)
    assert " ".join(c.text for c in chunks).split() == ["```", *words(0, 9).split(), "```"]


@pytest.mark.parametrize(
    "block",
    [
        "```sh\n# not a heading\n```",
        "~~~\n# not a heading\n```\n# still code\n~~~",
        "````md\n```\n# nested\n```\n````",
        "```\n# unclosed",
    ],
)
def test_hash_inside_fence_is_not_a_heading(block: str) -> None:
    [only] = chunk(f"# Real\n{block}", size=50)
    assert (only.section, only.text) == ("Real", block)


def test_inline_triple_backticks_do_not_open_a_fence() -> None:
    assert [c.section for c in chunk("```x``` text\n# Next\nbody")] == ["", "Next"]


def test_same_input_gives_same_chunks() -> None:
    documents = [Document(id=name, title=name, text="# H\n" + words(0, 50)) for name in ("a", "b")]
    config = ChunkingConfig(size_words=12, overlap_words=3)
    first = chunk_documents(documents, config)
    assert first == chunk_documents(documents, config)
    assert len({c.id for c in first}) == len(first)


@pytest.mark.parametrize(("size", "overlap"), [(0, 0), (10, 10), (10, 11), (10, -1)])
def test_invalid_config(size: int, overlap: int) -> None:
    with pytest.raises(ValidationError):
        ChunkingConfig(size_words=size, overlap_words=overlap)
