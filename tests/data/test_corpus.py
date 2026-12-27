"""Checks on the documents in data/docs."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

DOCS_DIR = Path(__file__).resolve().parents[2] / "data" / "docs"
DOC_PATHS = sorted(path for path in DOCS_DIR.glob("*.md") if path.name != "README.md")
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.DOTALL)
SLUG = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")


def split_document(path: Path) -> tuple[dict[str, Any], str]:
    match = FRONT_MATTER.match(path.read_text(encoding="utf-8"))
    assert match, f"{path.name} has no front matter"
    meta = yaml.safe_load(match.group(1))
    assert isinstance(meta, dict)
    return meta, match.group(2)


def test_corpus_size() -> None:
    assert 15 <= len(DOC_PATHS) <= 25


def test_titles_are_unique() -> None:
    titles = [split_document(path)[0]["title"] for path in DOC_PATHS]
    assert len(titles) == len(set(titles))


def test_readme_has_no_front_matter_and_states_origin() -> None:
    text = (DOCS_DIR / "README.md").read_text(encoding="utf-8")
    assert not text.startswith("---")
    assert "AI assistant" in text
    assert "not authoritative" in text


@pytest.mark.parametrize("path", DOC_PATHS, ids=lambda path: path.stem)
def test_front_matter(path: Path) -> None:
    meta, _ = split_document(path)
    assert set(meta) == {"id", "title", "tags", "license", "synthetic"}
    assert meta["id"] == path.stem
    assert SLUG.fullmatch(meta["id"])
    assert isinstance(meta["title"], str) and meta["title"].strip()
    assert isinstance(meta["tags"], list) and meta["tags"]
    assert all(isinstance(tag, str) and SLUG.fullmatch(tag) for tag in meta["tags"])
    assert len(meta["tags"]) == len(set(meta["tags"]))
    assert meta["license"] == "MIT"
    assert meta["synthetic"] is False


@pytest.mark.parametrize("path", DOC_PATHS, ids=lambda path: path.stem)
def test_body(path: Path) -> None:
    meta, body = split_document(path)
    assert 500 <= len(body.split()) <= 900
    assert re.findall(r"^# (.+)$", body, re.MULTILINE) == [meta["title"]]
    headings = re.findall(r"^## (.+)$", body, re.MULTILINE)
    assert len(headings) >= 4
    assert len(headings) == len(set(headings))
