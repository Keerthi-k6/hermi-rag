"""Cost per query from measured token counts and public list prices."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from pathlib import Path
from statistics import fmean

import yaml  # type: ignore[import-untyped,unused-ignore]
from pydantic import BaseModel, Field

from ..models import Answer, Usage

PRICES = Path("evals/prices.yaml")


class Price(BaseModel):
    input_usd_per_mtok: float = Field(ge=0)
    output_usd_per_mtok: float = Field(ge=0)
    source: str
    checked: date

    def cost(self, usage: Usage) -> float:
        return (
            usage.input_tokens * self.input_usd_per_mtok + usage.output_tokens * self.output_usd_per_mtok
        ) / 1e6


def find_price(model: str, path: Path = PRICES) -> Price | None:
    entry = yaml.safe_load(path.read_text(encoding="utf-8")).get(model)
    return Price.model_validate(entry) if entry else None


def token_scores(answers: Sequence[Answer], price: Price | None) -> dict[str, dict[str, float | int]]:
    """Means per question. Empty when a provider did not report its token counts."""
    usages = [answer.usage for answer in answers]
    if not usages or any(usage.estimated for usage in usages):
        return {}
    scores: dict[str, dict[str, float | int]] = {
        "input_tokens_mean": {"value": fmean(u.input_tokens for u in usages), "n": len(usages)},
        "output_tokens_mean": {"value": fmean(u.output_tokens for u in usages), "n": len(usages)},
    }
    if price:
        scores["cost_per_query_usd"] = {"value": fmean(price.cost(u) for u in usages), "n": len(usages)}
    return scores
