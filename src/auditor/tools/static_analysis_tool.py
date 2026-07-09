import json

from langchain_core.tools import tool

from auditor.context import get_repo_path, get_tool_timeout
from auditor.tools.eslint_tool import run_eslint
from auditor.tools.ruff_tool import run_ruff

_JS_TS_EXTENSIONS = (".js", ".jsx", ".ts", ".tsx")


# Input:  file_paths=["app.py", "ui.tsx", "README.md"],
#         repo_path="/Users/abd/my-app", timeout=30
#
# Partition:
#   py_files    = ["app.py"]          → run_ruff  →  ruff check --output-format=json app.py
#   js_ts_files = ["ui.tsx"]          → run_eslint → eslint --format json ui.tsx
#   README.md   ignored (not code)
#
# Output: {
#   "findings": [Finding.model_dump() from ruff] + [Finding.model_dump() from eslint],
#   "errors":   [skipped_reason, ...] for any tool that failed (ok=False),
# }
#
# This is the only place that knows ruff↔Python / eslint↔JS-TS — callers just pass paths.
def run_static_analysis(file_paths: list[str], repo_path: str, timeout: int) -> dict:
    """Single orchestrator-facing entry point for static analysis.

    Partitions file_paths by extension and dispatches to whichever underlying
    linter applies (ruff for Python, eslint for JS/TS), merging results into
    one findings/errors payload. This is the only place that knows which tool
    handles which language - callers never need to know ruff vs. eslint exists.
    """
    py_files = [f for f in file_paths if f.endswith(".py")]
    js_ts_files = [f for f in file_paths if f.endswith(_JS_TS_EXTENSIONS)]

    ruff_result = run_ruff(py_files, repo_path, timeout)
    eslint_result = run_eslint(js_ts_files, repo_path, timeout)

    findings = [f.model_dump() for f in ruff_result.findings] + [
        f.model_dump() for f in eslint_result.findings
    ]
    errors = [
        r.skipped_reason for r in (ruff_result, eslint_result) if not r.ok and r.skipped_reason
    ]
    return {"findings": findings, "errors": errors}


# Input:  file_paths=["app.py"]  (the only argument the LLM supplies)
#
# repo_path/timeout are never LLM-supplied - read from context (set by
# run_batch_node before this sub-agent runs), mirroring niti-agents'
# get_tenant_id() pattern in src/tools/metric_tools.py.
#
# Output: '{"findings": [...], "errors": []}'  (JSON *string*, not a dict, so
#         run_batch_node controls deserialization via json.loads(ToolMessage.content))
@tool
def static_analysis_tool(file_paths: list[str]) -> str:
    """Run static analysis (ruff for Python, eslint for JS/TS) on the given
    file paths. Returns a JSON object with "findings" and "errors"."""
    return json.dumps(run_static_analysis(file_paths, get_repo_path(), get_tool_timeout()))
