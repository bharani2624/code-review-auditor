import json
from concurrent.futures import ThreadPoolExecutor

from langchain_core.messages import HumanMessage, ToolMessage

from auditor.logging_utils import get_logger
from auditor.models.batch import OrchestratorOutput, TaskResult, TaskSpec
from auditor.state import AuditState
from auditor.workers.factory import get_worker_graph
from config.settings import settings

logger = get_logger("auditor.nodes.run_batch")

_FINDINGS_KEY = {
    "static_analysis": "findings",
    "security_scan": "findings",
    "git_history": "signals",
}

_TIMEOUTS = {
    "static_analysis": lambda: settings.static_analysis_timeout_seconds,
    "security_scan": lambda: settings.security_scan_timeout_seconds,
    "git_history": lambda: settings.git_history_timeout_seconds,
}


def _stringify_content(content) -> str:
    """Chat models (e.g. Gemini) may return message content as a list of
    content blocks rather than a plain string - normalize to text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                parts.append(block.get("text", ""))
        return "".join(parts)
    return str(content)


def _run_task(task: TaskSpec, repo_path: str) -> TaskResult:
    timeout = _TIMEOUTS[task.sub_agent]()
    try:
        worker_graph = get_worker_graph(task.sub_agent, repo_path, timeout)
        result = worker_graph.invoke({"messages": [HumanMessage(content=task.task)]})
    except Exception as e:
        logger.error("sub-agent %s failed: %s", task.sub_agent, e)
        return TaskResult(sub_agent=task.sub_agent, task=task.task, content="", error=str(e))

    messages = result.get("messages", [])

    # Tool-groundedness safeguard: findings/signals come ONLY from ToolMessage
    # payloads (the tool's actual return value), never from the agent's final
    # prose summary - that summary may only be used as free-text narration.
    key = _FINDINGS_KEY[task.sub_agent]
    tool_findings: list[dict] = []
    errors: list[str] = []
    saw_tool_call = False
    for message in messages:
        if isinstance(message, ToolMessage):
            saw_tool_call = True
            try:
                payload = json.loads(message.content)
            except (json.JSONDecodeError, TypeError):
                errors.append(f"{task.sub_agent}: malformed tool response")
                continue
            tool_findings.extend(payload.get(key, []))
            errors.extend(payload.get("errors", []))

    if not saw_tool_call:
        errors.append(f"{task.sub_agent} sub-agent never called its tool")

    final_content = _stringify_content(messages[-1].content) if messages else ""
    return TaskResult(
        sub_agent=task.sub_agent,
        task=task.task,
        content=final_content,
        tool_findings=tool_findings,
        error="; ".join(errors) if errors else None,
    )


def run_batch_node(state: AuditState) -> dict:
    batch = OrchestratorOutput(**state["current_batch"])
    repo_path = state["repo_path"]

    if batch.execution == "parallel" and len(batch.tasks) > 1:
        with ThreadPoolExecutor(max_workers=len(batch.tasks)) as executor:
            results = list(executor.map(lambda t: _run_task(t, repo_path), batch.tasks))
    else:
        results = [_run_task(t, repo_path) for t in batch.tasks]

    logger.info("run_batch executed %d task(s)", len(results))
    completed = state.get("completed_batches", []) + [[r.model_dump() for r in results]]
    return {"completed_batches": completed}
