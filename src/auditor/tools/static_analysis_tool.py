import json

from langchain_core.tools import tool

from auditor.tools.eslint_tool import run_eslint
from auditor.tools.ruff_tool import run_ruff

_JS_TS_EXTENSIONS = (".js", ".jsx", ".ts", ".tsx")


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


def build_static_analysis_tool(repo_path: str, timeout: int):
    """Bind repo_path/timeout at construction time (never LLM-supplied args) and
    return a `@tool`-wrapped function for the static_analysis ReAct sub-agent.
    """

    @tool
    def static_analysis_tool(file_paths: list[str]) -> str:
        """Run static analysis (ruff for Python, eslint for JS/TS) on the given
        file paths. Returns a JSON object with "findings" and "errors"."""
        return json.dumps(run_static_analysis(file_paths, repo_path, timeout))

    return static_analysis_tool
