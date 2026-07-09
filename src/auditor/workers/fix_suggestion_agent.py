from auditor.logging_utils import get_logger
from auditor.models.findings import AggregatedFinding, FixSuggestion
from auditor.settings import settings
from auditor.state import AuditState
from auditor.tools.autofix_tool import get_tool_autofix
from auditor.tools.llm_fix_tool import suggest_fix_llm

logger = get_logger("auditor.workers.fix_suggestion")


# Input:  finding=AggregatedFinding(id="app.py:1:F401", source_tools=["ruff"], ...),
#         repo_path="/Users/abd/my-app"
#
# Step (never crashes, never drops the finding):
#   1. Try a deterministic tool autofix first (no LLM) - strongest demo point.
#   2. If none exists, try a single scoped Gemini call.
#   3. If both are unavailable/fail, return suggestion_source="none" with a
#      logged reason - the finding still appears in the final report, unfixed.
#
# Output: FixSuggestion(finding_id="app.py:1:F401", suggestion_source=..., ...)
def _suggest_fix_for(finding: AggregatedFinding, repo_path: str) -> FixSuggestion:
    try:
        diff = get_tool_autofix(finding, repo_path, settings.static_analysis_timeout_seconds)
    except Exception as e:
        logger.warning("tool autofix errored for %s: %s", finding.id, e)
        diff = None

    if diff:
        return FixSuggestion(finding_id=finding.id, suggestion_source="tool_autofix", diff_text=diff)

    try:
        return suggest_fix_llm(finding, repo_path)
    except Exception as e:
        logger.error("llm fix suggestion failed for %s: %s", finding.id, e)
        return FixSuggestion(
            finding_id=finding.id,
            suggestion_source="none",
            reason=f"no tool autofix available and LLM call failed: {e}",
        )


# Input state:
#   aggregated_findings = [AggregatedFinding.model_dump(), ...]  (from aggregator_node)
#   repo_path = "/Users/abd/my-app"
#
# Output state update:
#   {"fix_suggestions": [FixSuggestion.model_dump(), ...]}  (one per aggregated finding)
def fix_suggestion_agent_node(state: AuditState) -> dict:
    aggregated = [AggregatedFinding(**f) for f in state.get("aggregated_findings", [])]
    repo_path = state["repo_path"]

    suggestions = [_suggest_fix_for(finding, repo_path) for finding in aggregated]

    by_source = {"tool_autofix": 0, "llm_suggested": 0, "none": 0}
    for s in suggestions:
        by_source[s.suggestion_source] += 1
    logger.info(
        "fix suggestion agent: %d tool_autofix, %d llm_suggested, %d none",
        by_source["tool_autofix"],
        by_source["llm_suggested"],
        by_source["none"],
    )
    return {"fix_suggestions": [s.model_dump() for s in suggestions]}
