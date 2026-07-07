from config.settings import settings
from auditor.logging_utils import get_logger
from auditor.models.findings import RuffRunResult
from auditor.models.plan import FileAgentPlan
from auditor.state import AuditState
from auditor.tools.tool_runner import ToolRunner

logger = get_logger("auditor.workers.static_analysis")


def static_analysis_agent_node(state: AuditState) -> dict:
    plans = [FileAgentPlan(**p) for p in state.get("file_plans", [])]
    py_files = [p.file for p in plans if p.run_static_analysis and p.file.endswith(".py")]

    runner = ToolRunner(state["repo_path"], settings.ruff_timeout_seconds)
    result = RuffRunResult(**runner.run("ruff", py_files))

    errors = [result.skipped_reason] if not result.ok and result.skipped_reason else []
    logger.info(
        "static analysis agent: %d finding(s), %d error(s)", len(result.findings), len(errors)
    )
    return {
        "static_findings": [f.model_dump() for f in result.findings],
        "static_analysis_errors": errors,
    }
