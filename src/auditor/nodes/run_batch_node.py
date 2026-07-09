import json
from concurrent.futures import ThreadPoolExecutor

from langchain_core.messages import HumanMessage, ToolMessage

from auditor.context import set_repo_path, set_tool_timeout
from auditor.logging_utils import get_logger
from auditor.models.batch import OrchestratorOutput, TaskResult, TaskSpec
from auditor.settings import settings
from auditor.state import AuditState
from auditor.workers.factory import get_worker_graph

logger = get_logger("auditor.nodes.run_batch")

# Which JSON key each sub-agent's tool puts its structured results under.
# static/security → "findings"; git_history → "signals"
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


# Input:  "hello"                          → Output: "hello"
# Input:  [{"type":"text","text":"hi"}]    → Output: "hi"   (Gemini content-block shape)
# Input:  ["a", {"text":"b"}]              → Output: "ab"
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


# Input:  TaskSpec(sub_agent="static_analysis", task='Run on these files: ["app.py"]'),
#         repo_path="/Users/abd/my-app"
#
# What happens inside:
#   0. set_repo_path/set_tool_timeout - IMPORTANT: this must happen here, inside
#      the function that actually executes on the worker thread, not once
#      upfront in run_batch_node before spawning threads. A ContextVar set in
#      the main thread is invisible to a separate OS thread spawned via
#      ThreadPoolExecutor (each thread gets its own default context - only
#      asyncio Tasks inherit a copy automatically). Since _run_task itself is
#      what executor.map() runs on each worker thread, setting the context
#      here means the static_analysis_tool/etc. call further down this same
#      call stack (same thread) sees the values just set.
#   1. get_worker_graph("static_analysis") builds a ReAct agent with static_analysis_tool
#   2. worker_graph.invoke({messages: [HumanMessage(...)]})
#      → agent may call the tool → ToolMessage JSON like
#        '{"findings":[{"file":"app.py","line":1,"rule_id":"F401",...}],"errors":[]}'
#      → agent may also emit a final AIMessage prose summary
#   3. We iterate messages and ONLY trust ToolMessage payloads for tool_findings
#
# Adversarial example:
#   ToolMessage: {"findings":[]}
#   AIMessage:   "I suspect SQL injection on line 12"
#   → tool_findings stays []  (prose hallucination does NOT leak in)
#
# Output: TaskResult(sub_agent=..., content=<final prose>, tool_findings=[...], error=None|str)
def _run_task(task: TaskSpec, repo_path: str) -> TaskResult:
    set_repo_path(repo_path)
    set_tool_timeout(_TIMEOUTS[task.sub_agent]())
    try:
        worker_graph = get_worker_graph(task.sub_agent)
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
            # key is "findings" or "signals" depending on sub_agent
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


# Input state:
#   current_batch = OrchestratorOutput with tasks=[static, security, git_history]
#   repo_path     = "/Users/abd/my-app"
#
# execution="parallel" + >1 tasks → ThreadPoolExecutor runs all three _run_task calls at once
# execution="sequential"          → one after another
#
# Output state update:
#   completed_batches = [ [...previous...], [TaskResult.dict, TaskResult.dict, ...] ]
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
