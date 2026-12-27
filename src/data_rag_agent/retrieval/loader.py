"""Load Markdown files with YAML front matter."""

from __future__ import annotations

import re
from pathlib import Path

import yaml  # type: ignore[import-untyped,unused-ignore]
from pydantic import BaseModel, Field, ValidationError

from ..models import Document

_FRONT_MATTER = re.compile(r"\A---[ \t]*\n(.*?)^---[ \t]*(?:\n|\Z)", re.DOTALL | re.MULTILINE)


class DocumentLoadError(ValueError):
    """A document directory or file is invalid. The message names the path."""


class _FrontMatter(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    tags: tuple[str, ...] = ()
    # Checked for type only: `Document` does not carry these two.
    license: str | None = None
    synthetic: bool | None = None


def load_documents(directory: Path) -> list[Document]:
    """Load every `*.md` file under `directory` except READMEs, ordered by relative path."""
    if not directory.is_dir():
        raise DocumentLoadError(f"{directory}: not a directory")
    documents: dict[str, Document] = {}
    paths = [path for path in directory.rglob("*.md") if path.name != "README.md"]
    for source_path in sorted(path.relative_to(directory).as_posix() for path in paths):
        document = _parse((directory / source_path).read_text(encoding="utf-8-sig"), source_path)
        if document.id in documents:
            first = documents[document.id].source_path
            raise DocumentLoadError(f"{source_path}: duplicate id {document.id!r}, already used by {first}")
        documents[document.id] = document
    return list(documents.values())


def _parse(raw: str, source_path: str) -> Document:
    match = _FRONT_MATTER.match(raw)
    if match is None:
        raise DocumentLoadError(f"{source_path}: missing YAML front matter")
    try:
        meta = _FrontMatter.model_validate(yaml.safe_load(match.group(1)) or {})
    except yaml.YAMLError as exc:
        raise DocumentLoadError(f"{source_path}: invalid YAML front matter: {exc}") from exc
    except ValidationError as exc:
        raise DocumentLoadError(f"{source_path}: invalid front matter: {_describe(exc)}") from exc
    return Document(
        id=meta.id,
        title=meta.title,
        text=raw[match.end() :].strip(),
        tags=meta.tags,
        source_path=source_path,
    )


def _describe(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(map(str, item['loc'])) or 'front matter'}: {item['msg']}" for item in error.errors()
    )
