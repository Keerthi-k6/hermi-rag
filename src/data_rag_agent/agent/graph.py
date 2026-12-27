"""LangGraph wiring for the steps in `nodes.py`."""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph  # type: ignore[import-not-found,unused-ignore]

from ..models import Answer, ChatRequest
from ..observability.recorder import Emit, Recorder, discard
from .nodes import Nodes, Run, State, next_after_guard, next_after_route, next_after_synthesize


class Agent:
    def __init__(self, nodes: Nodes) -> None:
        graph = StateGraph(State)
        graph.add_node("route", nodes.route)
        graph.add_node("retrieve", nodes.retrieve)
        graph.add_node("query", nodes.query)
        graph.add_node("synthesize", nodes.synthesize)
        graph.add_node("guard", nodes.guard)
        graph.add_node("finish", nodes.finish)
        graph.add_edge(START, "route")
        graph.add_conditional_edges("route", next_after_route, ["retrieve", "query", "finish"])
        graph.add_edge("retrieve", "synthesize")
        graph.add_edge("query", "synthesize")
        graph.add_conditional_edges("synthesize", next_after_synthesize, ["guard", "finish"])
        graph.add_conditional_edges("guard", next_after_guard, ["synthesize", "finish"])
        graph.add_edge("finish", END)
        self._graph = graph.compile()

    async def run(self, request: ChatRequest, emit: Emit = discard) -> Answer:
        recorder = Recorder(emit)
        async with recorder.request():
            state = await self._graph.ainvoke({"run": Run(request, recorder)})
        answer: Answer = state["answer"]
        return answer
