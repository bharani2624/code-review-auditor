import json

from langchain_core.tools import tool

from auditor.tools.semgrep_tool import run_semgrep

_SCANNABLE_EXTENSIONS = (".py", ".js", ".jsx", ".ts", ".tsx")


# Input:  file_paths=["app.py", "README.md"],
#         repo_path="/Users/abd/my-app", timeout=60
#
# Filter: scannable = ["app.py"]   (README.md dropped)
#
# Command (via run_semgrep):
#   semgrep --config=p/security-audit --json app.py
#
# Output: {
#   "findings": [Finding.model_dump(), ...],
#   "errors":   ["semgrep not installed"]  # only if ok=False
# }
def run_security_scan(file_paths: list[str], repo_path: str, timeout: int) -> dict:
    """Single orchestrator-facing entry point for security scanning.

    Today delegates entirely to semgrep, but kept as its own module - same
    rationale as static_analysis_tool.py - so a second scanner can be added
    later by extending this one file.
    """
    scannable = [f for f in file_paths if f.endswith(_SCANNABLE_EXTENSIONS)]
    result = run_semgrep(scannable, repo_path, timeout)

    findings = [f.model_dump() for f in result.findings]
    errors = [result.skipped_reason] if not result.ok and result.skipped_reason else []
    return {"findings": findings, "errors": errors}


def build_security_scan_tool(repo_path: str, timeout: int):
    """Bind repo_path/timeout at construction time and return a `@tool`-wrapped
    function for the security_scan ReAct sub-agent."""

    @tool
    def security_scan_tool(file_paths: list[str]) -> str:
        """Run a security-focused static scan (semgrep) on the given file paths.
        Returns a JSON object with "findings" and "errors"."""
        return json.dumps(run_security_scan(file_paths, repo_path, timeout))

    return security_scan_tool
