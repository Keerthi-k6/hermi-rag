from hermi_rag.evals.golden import GoldenItem
from hermi_rag.evals.golden_check import problems
from hermi_rag.models import Route


def item(**changes: object) -> GoldenItem:
    fields = {
        "id": "a",
        "category": "docs",
        "question": "q",
        "expected_route": Route.DOCS,
        "must_refuse": False,
    }
    return GoldenItem.model_validate(fields | {"relevant_docs": ["spark-tuning"]} | changes)


def test_valid_question_has_no_problems() -> None:
    assert problems([item()]) == []


def test_mistakes_are_named() -> None:
    bad_sql = item(id="b", question="r", relevant_docs=[], reference_sql="SELECT nope FROM orders")
    found = problems([item(), item(relevant_docs=["spark-tunning"]), bad_sql])
    assert "duplicate id: a" in found and "duplicate question: q" in found
    assert "a: unknown document spark-tunning" in found
    assert any(line.startswith("b: reference SQL failed") for line in found)
