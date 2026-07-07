from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from auditor.logging_utils import get_logger
from auditor.nodes.planner_node import planner_node
from auditor.state import AuditState
from auditor.workers.static_analysis_agent import static_analysis_agent_node

logger = get_logger("auditor.graph")


def _stub_writer_node(state: AuditState) -> dict:
    logger.info("stub writer: %d static finding(s)", len(state.get("static_findings", [])))
    return {}


def build_graph():
    workflow = StateGraph(AuditState)
    workflow.add_node("planner", planner_node)
    workflow.add_node("static_analysis_agent", static_analysis_agent_node)
    workflow.add_node("writer_stub", _stub_writer_node)

    workflow.set_entry_point("planner")
    workflow.add_edge("planner", "static_analysis_agent")
    workflow.add_edge("static_analysis_agent", "writer_stub")
    workflow.add_edge("writer_stub", END)

    return workflow.compile(checkpointer=MemorySaver())
