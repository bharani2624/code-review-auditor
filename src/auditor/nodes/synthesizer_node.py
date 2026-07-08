from auditor.logging_utils import get_logger
from auditor.models.batch import TaskResult
from auditor.state import AuditState

logger = get_logger("auditor.nodes.synthesizer")

_STATE_KEYS = {
    "static_analysis": ("static_findings", "static_analysis_errors"),
    "security_scan": ("security_findings", "security_scan_errors"),
    "git_history": ("git_history_signals", "git_history_errors"),
}


def synthesizer_node(state: AuditState) -> dict:
    """Mechanical, no LLM call: unpacks completed_batches (heterogeneous ReAct
    conversation results) back into the same typed state lists the old plain
    workers used to populate directly.
    """
    updates: dict[str, list] = {}
    for findings_key, errors_key in _STATE_KEYS.values():
        updates[findings_key] = []
        updates[errors_key] = []

    for batch in state.get("completed_batches", []):
        for result_dict in batch:
            result = TaskResult(**result_dict)
            findings_key, errors_key = _STATE_KEYS[result.sub_agent]
            updates[findings_key].extend(result.tool_findings)
            if result.error:
                updates[errors_key].append(result.error)

    logger.info(
        "synthesizer routed %d static, %d security, %d git-history signal(s)",
        len(updates["static_findings"]),
        len(updates["security_findings"]),
        len(updates["git_history_signals"]),
    )
    return updates
