from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from auditor.logging_utils import get_logger
from auditor.nodes.aggregator_node import aggregator_node
from auditor.nodes.orchestrator_node import orchestrator_node
from auditor.nodes.run_batch_node import run_batch_node
from auditor.nodes.synthesizer_node import synthesizer_node
from auditor.state import AuditState
from auditor.workers.fix_suggestion_agent import fix_suggestion_agent_node

logger = get_logger("auditor.graph")


def _stub_writer_node(state: AuditState) -> dict:
    logger.info(
        "stub writer: %d aggregated finding(s), %d fix suggestion(s)",
        len(state.get("aggregated_findings", [])),
        len(state.get("fix_suggestions", [])),
    )
    return {}


def _route_after_orchestrator(state: AuditState) -> str:
    batch = state.get("current_batch") or {}
    return "run_batch" if batch.get("tasks") else "synthesizer"


def _route_after_batch(state: AuditState) -> str:
    # In practice the orchestrator always sets done=True after one batch (no
    # iterative re-investigation need in this pipeline) - the loop-back edge
    # adaptive re-scan. Not expected to fire; see docs/subagent-architecture.md.
    batch = state.get("current_batch") or {}
    return "synthesizer" if batch.get("done", True) else "orchestrator"


def build_graph():
    workflow = StateGraph(AuditState)
    workflow.add_node("orchestrator", orchestrator_node)
    workflow.add_node("run_batch", run_batch_node)
    workflow.add_node("synthesizer", synthesizer_node)
    workflow.add_node("aggregator", aggregator_node)
    workflow.add_node("fix_suggestion_agent", fix_suggestion_agent_node)
    workflow.add_node("writer_stub", _stub_writer_node)

    workflow.set_entry_point("orchestrator")
    workflow.add_conditional_edges(
        "orchestrator",
        _route_after_orchestrator,
        {"run_batch": "run_batch", "synthesizer": "synthesizer"},
    )
    workflow.add_conditional_edges(
        "run_batch",
        _route_after_batch,
        {"synthesizer": "synthesizer", "orchestrator": "orchestrator"},
    )
    workflow.add_edge("synthesizer", "aggregator")
    workflow.add_edge("aggregator", "fix_suggestion_agent")
    workflow.add_edge("fix_suggestion_agent", "writer_stub")
    workflow.add_edge("writer_stub", END)

    return workflow.compile(checkpointer=MemorySaver())
