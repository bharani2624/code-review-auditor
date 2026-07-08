import json

from langchain_core.messages import HumanMessage, SystemMessage

from auditor.llm import get_llm
from auditor.llm_utils import invoke_structured_with_retry
from auditor.logging_utils import get_logger
from auditor.models.batch import OrchestratorOutput, TaskSpec
from auditor.models.diff import ChangedFile, DiffResult
from auditor.prompts.loader import load_node_prompt
from auditor.state import AuditState

logger = get_logger("auditor.nodes.orchestrator")

_CODE_LANGUAGES = {"python", "javascript", "typescript"}
_ALL_SUB_AGENTS = ("static_analysis", "security_scan", "git_history")


# Input:  DiffResult(changed_files=[ChangedFile(path="app.py", language="python"),
#                                    ChangedFile(path="README.md", language="markdown")])
# Output: [ChangedFile(path="app.py", language="python")]   (README.md dropped)
def _code_files(diff: DiffResult) -> list[ChangedFile]:
    return [f for f in diff.changed_files if f.language in _CODE_LANGUAGES]


# Input:  sub_agent="git_history",
#         files=[ChangedFile(path="app.py", added_lines=[1,2,3])]
# Output: 'Run on these files: ["app.py"] with these added line ranges: {"app.py": [1, 2, 3]}'
#
# Input:  sub_agent="static_analysis", files=[ChangedFile(path="app.py")]
# Output: 'Run on these files: ["app.py"]'
def _build_task_text(sub_agent: str, files: list[ChangedFile]) -> str:
    paths = [f.path for f in files]
    if sub_agent == "git_history":
        line_ranges = {f.path: f.added_lines for f in files}
        return (
            f"Run on these files: {json.dumps(paths)} "
            f"with these added line ranges: {json.dumps(line_ranges)}"
        )
    return f"Run on these files: {json.dumps(paths)}"


# Deterministic fallback used when the Gemini call fails (or is used to patch
# in an omitted sub-agent - see the contract-enforcement block below).
#
# Input:  DiffResult with one code file "app.py"
# Output: OrchestratorOutput(
#           done=True, execution="parallel",
#           tasks=[TaskSpec(sub_agent="static_analysis", task='Run on these files: ["app.py"]'),
#                  TaskSpec(sub_agent="security_scan",   task='Run on these files: ["app.py"]'),
#                  TaskSpec(sub_agent="git_history",     task='Run on these files: ["app.py"] with ...')],
#         )
def _rule_based_batch(diff: DiffResult) -> OrchestratorOutput:
    files = _code_files(diff)
    if not files:
        return OrchestratorOutput(done=True, tasks=[], notes=["no applicable code files"])
    tasks = [
        TaskSpec(sub_agent=sub_agent, task=_build_task_text(sub_agent, files))
        for sub_agent in _ALL_SUB_AGENTS
    ]
    return OrchestratorOutput(done=True, tasks=tasks, execution="parallel")


# Input state:
#   diff_result = DiffResult(changed_files=[ChangedFile(path="app.py", language="python", ...)])
#
# Step:
#   1. Ask Gemini (.with_structured_output(OrchestratorOutput)) to decide which
#      sub-agents apply and build each one's task text - see prompts/nodes/orchestrator.xml
#   2. On any LLM failure (after 1 retry), fall back to _rule_based_batch (all
#      3 sub-agents get a task whenever there's at least one code file)
#   3. Contract enforcement: even on the LLM path, if a sub-agent that has
#      applicable files got no task at all, inject a deterministic one for it
#      (mirrors the old planner_node's per-file omission safety net)
#
# Output state update:
#   {"current_batch": OrchestratorOutput(...).model_dump()}
def orchestrator_node(state: AuditState) -> dict:
    diff = DiffResult(**state["diff_result"])
    files = _code_files(diff)

    try:
        prompt_text = load_node_prompt("orchestrator").replace(
            "__CHANGED_FILES_JSON__",
            json.dumps([f.model_dump() for f in diff.changed_files]),
        )
        structured_llm = get_llm(temperature=0.0).with_structured_output(OrchestratorOutput)
        output: OrchestratorOutput = invoke_structured_with_retry(
            structured_llm,
            [
                SystemMessage(content=prompt_text),
                HumanMessage(content="Decide the batch of sub-agent tasks for this diff."),
            ],
        )
    except Exception as e:
        logger.error(
            "orchestrator LLM call failed after retry, falling back to rule-based batch: %s", e
        )
        output = _rule_based_batch(diff)

    # Contract enforcement: if applicable code files exist but the LLM's batch
    # omitted a sub-agent entirely, inject a deterministic task for it rather
    # than silently skipping that capability.
    if files:
        covered = {t.sub_agent for t in output.tasks}
        for sub_agent in _ALL_SUB_AGENTS:
            if sub_agent not in covered:
                logger.warning("orchestrator omitted %s; injecting fallback task", sub_agent)
                output = output.model_copy(
                    update={
                        "tasks": output.tasks
                        + [TaskSpec(sub_agent=sub_agent, task=_build_task_text(sub_agent, files))]
                    }
                )

    logger.info(
        "orchestrator produced %d task(s), execution=%s", len(output.tasks), output.execution
    )
    return {"current_batch": output.model_dump()}
