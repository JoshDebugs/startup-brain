"""LangGraph wiring for the license-audit workflow.

Three nodes, linear edges. Kept deliberately simple — branching/loops earn their
complexity in later workflows, not in the introductory one.
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from brain.agents.nodes import auditor_node, communicator_node, investigator_node
from brain.agents.state import AuditState


def build_audit_graph():
    g = StateGraph(AuditState)
    g.add_node("auditor", auditor_node)
    g.add_node("investigator", investigator_node)
    g.add_node("communicator", communicator_node)
    g.add_edge(START, "auditor")
    g.add_edge("auditor", "investigator")
    g.add_edge("investigator", "communicator")
    g.add_edge("communicator", END)
    return g.compile()
