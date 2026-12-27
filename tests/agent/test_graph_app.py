"""The compiled LangGraph graph, end to end over scripted components."""

from __future__ import annotations

from typing import Any

import pytest

from data_rag_agent.models import ChatRequest, Route, SqlResult

pytestmark = pytest.mark.app

FACT = "Raft elects one leader per term."
ROWS = SqlResult(sql="SELECT 42", columns=["n"], rows=[[42]], row_count=1)


def build(llm: Any, retriever: Any, sql: Any) -> Any:
    from data_rag_agent.agent.graph import Agent
    from data_rag_agent.agent.nodes import Nodes

    return Agent(Nodes(llm, retriever, sql, max_retries=1))


async def test_hybrid_joins_both_branches_once(
    scripted_llm: Any, fixed_retriever: Any, scripted_sql: Any, event_log: Any
) -> None:
    llm = scripted_llm(
        route=['{"route": "hybrid"}'],
        sql=["SELECT 42"],
        synthesize=["Raft elects one leader per term [D1]. There are 42 [S1]."],
    )
    agent = build(llm, fixed_retriever(FACT), scripted_sql(ROWS))
    answer = await agent.run(ChatRequest(question="Raft and the count?"), event_log)
    assert [c.marker for c in answer.citations] == ["D1", "S1"]
    assert [task for task, _ in llm.calls].count("synthesize") == 1
    assert event_log.names[-1] == "final"


async def test_ungrounded_draft_is_retried_then_refused(
    scripted_llm: Any, fixed_retriever: Any, scripted_sql: Any
) -> None:
    llm = scripted_llm(route=['{"route": "docs"}'], synthesize=["Nope.", "Nope."])
    answer = await build(llm, fixed_retriever(FACT), scripted_sql()).run(ChatRequest(question="Raft?"))
    assert answer.refusal_reason == "ungrounded"
    assert answer.retries == 1


async def test_refusal_skips_retrieval_and_sql(
    scripted_llm: Any, fixed_retriever: Any, scripted_sql: Any
) -> None:
    llm = scripted_llm(route=['{"route": "refuse"}'])
    answer = await build(llm, fixed_retriever(FACT), scripted_sql()).run(ChatRequest(question="Weather?"))
    assert answer.route is Route.REFUSE
    assert answer.chunks == []
