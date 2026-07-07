from auditor.logging_utils import get_logger
from auditor.models.diff import DiffResult
from auditor.models.plan import FileAgentPlan, PlannerOutput
from auditor.state import AuditState

logger = get_logger("auditor.nodes.planner")

_CODE_LANGUAGES = {"python", "javascript", "typescript"}


def planner_node(state: AuditState) -> dict:
    diff = DiffResult(**state["diff_result"])
    plans = []
    for f in diff.changed_files:
        is_code = f.language in _CODE_LANGUAGES
        plans.append(
            FileAgentPlan(
                file=f.path,
                run_static_analysis=is_code,
                run_security_scan=is_code,
                run_git_history=is_code,
                reason="code file" if is_code else "non-code file, skipped",
            )
        )
        logger.debug("planner decision for %s: run_static_analysis=%s", f.path, is_code)

    output = PlannerOutput(file_plans=plans)
    logger.info("planner produced %d file plan(s)", len(output.file_plans))
    return {"file_plans": [p.model_dump() for p in output.file_plans]}
