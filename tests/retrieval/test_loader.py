from pathlib import Path

import pytest

from data_rag_agent.retrieval import DocumentLoadError, load_documents


def write(directory: Path, name: str, front_matter: str, body: str = "Body.") -> None:
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{front_matter}\n---\n\n{body}\n", encoding="utf-8")


def test_loads_all_fields_in_path_order(tmp_path: Path) -> None:
    write(tmp_path, "b.md", "id: b\ntitle: B")
    write(
        tmp_path,
        "a/nested.md",
        "id: a\ntitle: A\ntags: [kafka, streaming]\nlicense: MIT\nsynthetic: true",
        "# Heading\n\n---\n\nAfter a rule.",
    )
    documents = load_documents(tmp_path)
    assert [document.id for document in documents] == ["a", "b"]
    first = documents[0]
    assert first.title == "A"
    assert first.tags == ("kafka", "streaming")
    assert first.source_path == "a/nested.md"
    assert first.text == "# Heading\n\n---\n\nAfter a rule."


def test_ignores_other_file_types(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("no front matter", encoding="utf-8")
    assert load_documents(tmp_path) == []


def test_ignores_the_readme(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("About these docs.", encoding="utf-8")
    write(tmp_path, "a.md", "id: a\ntitle: A")
    assert [document.id for document in load_documents(tmp_path)] == ["a"]


def test_empty_body_is_allowed(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("---\nid: a\ntitle: A\n---", encoding="utf-8")
    assert load_documents(tmp_path)[0].text == ""


@pytest.mark.parametrize(
    ("front_matter", "message"),
    [
        ("title: A", r"bad\.md: .*id: Field required"),
        ("id: ''\ntitle: A", r"bad\.md: .*id: "),
        ("id: a", r"bad\.md: .*title: Field required"),
        ("id: a\ntitle: A\ntags: kafka", r"bad\.md: .*tags: "),
        ("- a\n- b", r"bad\.md: invalid front matter"),
        ("id: [a", r"bad\.md: invalid YAML"),
        ("", r"bad\.md: .*id: Field required"),
    ],
)
def test_invalid_front_matter_names_file_and_field(tmp_path: Path, front_matter: str, message: str) -> None:
    write(tmp_path, "bad.md", front_matter)
    with pytest.raises(DocumentLoadError, match=message):
        load_documents(tmp_path)


def test_missing_front_matter(tmp_path: Path) -> None:
    (tmp_path / "plain.md").write_text("# Just Markdown", encoding="utf-8")
    with pytest.raises(DocumentLoadError, match=r"plain\.md: missing YAML front matter"):
        load_documents(tmp_path)


def test_duplicate_id_names_both_files(tmp_path: Path) -> None:
    write(tmp_path, "one.md", "id: same\ntitle: One")
    write(tmp_path, "two.md", "id: same\ntitle: Two")
    with pytest.raises(DocumentLoadError, match=r"two\.md: duplicate id 'same', already used by one\.md"):
        load_documents(tmp_path)


def test_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(DocumentLoadError, match="not a directory"):
        load_documents(tmp_path / "absent")
