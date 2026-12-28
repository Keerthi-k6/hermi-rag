from datetime import date

import pytest

from hermi_rag.evals.cost import Price, find_price, token_scores
from hermi_rag.models import Answer, Route, Usage

PRICE = Price(input_usd_per_mtok=1, output_usd_per_mtok=4, source="https://x", checked=date(2026, 1, 1))


def answer(input_tokens: int, output_tokens: int, estimated: bool = False) -> Answer:
    usage = Usage(input_tokens=input_tokens, output_tokens=output_tokens, estimated=estimated)
    return Answer(text="t", route=Route.DOCS, usage=usage)


def test_cost_is_the_mean_over_questions() -> None:
    scores = token_scores([answer(1_000_000, 0), answer(0, 1_000_000)], PRICE)
    assert scores["cost_per_query_usd"] == {"value": pytest.approx(2.5), "n": 2}
    assert scores["input_tokens_mean"]["value"] == 500_000


def test_estimated_tokens_are_not_reported_as_measured() -> None:
    assert token_scores([answer(10, 1), answer(10, 1, estimated=True)], PRICE) == {}


def test_unknown_model_has_no_price() -> None:
    assert find_price("no-such-model") is None
    assert "cost_per_query_usd" not in token_scores([answer(10, 1)], None)
