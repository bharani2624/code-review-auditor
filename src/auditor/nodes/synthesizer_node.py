from auditor.logging_utils import get_logger
from auditor.models.batch import TaskResult
from auditor.state import AuditState

logger = get_logger("auditor.nodes.synthesizer")

# Routing table: sub_agent name → (findings-list key in AuditState, errors-list key)
_STATE_KEYS = {
    "static_analysis": ("static_findings", "static_analysis_errors"),
    "security_scan": ("security_findings", "security_scan_errors"),
    "git_history": ("git_history_signals", "git_history_errors"),
}


# Input state:
#   completed_batches = [[
#     {"sub_agent":"static_analysis","tool_findings":[{"file":"app.py","rule_id":"F401"}],
#      "error":None, ...},
#     {"sub_agent":"security_scan","tool_findings":[],"error":"semgrep not installed",...},
#     {"sub_agent":"git_history","tool_findings":[{"file":"app.py","touch_count":4}],
#      "error":None,...},
#   ]]
#
# Step: no LLM — walk every TaskResult and dump its tool_findings into the matching
# typed list. Errors (if any) go to the matching *_errors list.
#
# Output state update:
#   {
#     "static_findings":      [{"file":"app.py","rule_id":"F401"}],
#     "static_analysis_errors": [],
#     "security_findings":     [],
#     "security_scan_errors":  ["semgrep not installed"],
#     "git_history_signals":   [{"file":"app.py","touch_count":4}],
#     "git_history_errors":    [],
#   }
#
# Note: lists are reset (not appended to prior state) so each audit gets a clean snapshot.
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
