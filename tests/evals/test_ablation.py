from typing import Any

from hermi_rag.agent.nodes import SqlOptions
from hermi_rag.evals.ablation import SqlItem, Variant, score
from hermi_rag.models import SqlResult

ITEM = SqlItem(id="a", question="How many orders?", reference_sql="SELECT 5")
RIGHT = SqlResult(sql="s", columns=["n"], rows=[[5]])
WRONG = SqlResult(sql="s", columns=["n"], rows=[[6]])


async def test_accuracy_covers_every_repeat(scripted_llm: Any, scripted_sql: Any) -> None:
    llm = scripted_llm(sql=["SELECT 5", "SELECT 6"])
    result = await score(
        Variant("v", 0, SqlOptions()), [ITEM], llm, scripted_sql(RIGHT, RIGHT, WRONG, RIGHT), None, repeats=2
    )
    assert result["accuracy_per_run"] == [1.0, 0.0]
    assert result["accuracy"] == 0.5
    assert result["correct_runs"] == {"a": 1}
    assert result["cost_per_query_usd"] is None
    assert result["input_tokens_mean"] == 10


async def test_options_reach_the_prompt(scripted_llm: Any, scripted_sql: Any) -> None:
    llm = scripted_llm(sql=["SELECT 5"], link_schema=['{"orders": ["status"]}'])
    options = SqlOptions(link_schema=True, rules=True, examples=1)
    await score(Variant("v", 0, options), [ITEM], llm, scripted_sql(RIGHT, RIGHT), None, repeats=1)
    system = llm.calls[1][1][0].content
    assert "Conventions:" in system and "Examples of questions" in system
    assert "orders:" in system and "customers:" not in system


async def test_empty_result_is_retried_once(scripted_llm: Any, scripted_sql: Any) -> None:
    llm = scripted_llm(sql=["SELECT 1", "SELECT 5"])
    empty = SqlResult(sql="s", columns=["n"], rows=[])
    result = await score(
        Variant("v", 1, SqlOptions()), [ITEM], llm, scripted_sql(empty, RIGHT, RIGHT), None, repeats=1
    )
    assert result["accuracy"] == 1.0
    assert "no rows" in llm.calls[1][1][-1].content
