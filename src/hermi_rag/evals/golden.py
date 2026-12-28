"""Load golden questions."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml  # type: ignore[import-untyped,unused-ignore]
from pydantic import BaseModel, ConfigDict, TypeAdapter

from ..models import Route

# `interim` is AI-written and only exercises the pipeline. `dev` and `heldout` are written by hand.
SPLITS = ("interim", "dev", "heldout")


class GoldenItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    category: Literal["docs", "sql", "hybrid", "out_of_scope", "injection"]
    question: str
    expected_route: Route
    relevant_docs: list[str] = []
    reference_sql: str | None = None
    must_refuse: bool
    # Where a hand-written question came from.
    origin: Literal["own", "colleague"] | None = None


def load_golden(directory: Path, split: str) -> list[GoldenItem]:
    data = yaml.safe_load((directory / f"{split}.yaml").read_text(encoding="utf-8"))
    return TypeAdapter(list[GoldenItem]).validate_python(data or [])
