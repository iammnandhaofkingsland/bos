"""The LangGraph workflow.

START ─┬─(new utterance)─► understand ► resolve ► gate ─┬─(write)──► orders ► production ► logistics ► ledger ► inventory ► collections ► analytics ► respond ► END
       │                                                ├─(question)───────────────────────────────────────────────────────────────► analytics ┘
       │                                                └─(needs OK / not understood / not allowed)──────────────────────────────────────► respond
       └─(confirmed plan)──────────────────────────────────────────► orders …
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.agents import nodes
from app.agents.state import BOSState


def build_graph():
    g = StateGraph(BOSState)
    g.add_node("understand", nodes.understand_node)
    g.add_node("resolve", nodes.resolve_node)
    g.add_node("gate", nodes.gate_node)
    g.add_node("orders", nodes.orders_node)
    g.add_node("production", nodes.production_node)
    g.add_node("logistics", nodes.logistics_node)
    g.add_node("ledger", nodes.ledger_node)
    g.add_node("inventory", nodes.inventory_node)
    g.add_node("collections", nodes.collections_node)
    g.add_node("analytics", nodes.analytics_node)
    g.add_node("respond", nodes.respond_node)

    g.add_conditional_edges(START, nodes.route_start, {"understand": "understand", "execute": "orders"})
    g.add_edge("understand", "resolve")
    g.add_edge("resolve", "gate")
    g.add_conditional_edges("gate", nodes.route_after_gate, {"execute": "orders", "answer": "analytics", "stop": "respond"})
    for a, b in [("orders", "production"), ("production", "logistics"), ("logistics", "ledger"), ("ledger", "inventory"),
                 ("inventory", "collections"), ("collections", "analytics"), ("analytics", "respond")]:
        g.add_edge(a, b)
    g.add_edge("respond", END)
    return g.compile()


GRAPH = build_graph()


def mermaid() -> str:
    return GRAPH.get_graph().draw_mermaid()
