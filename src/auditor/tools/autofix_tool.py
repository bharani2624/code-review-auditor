import subprocess

from auditor.logging_utils import get_logger
from auditor.models.findings import AggregatedFinding

logger = get_logger("auditor.tools.autofix")


# Input:  finding.file="app.py", finding.raw_by_tool["ruff"]["code"]="F401",
#         repo_path="/Users/abd/my-app", timeout=30
#
# Command used (preview only - never writes to the working tree):
#   ruff check --fix --diff --select F401 app.py
#   (cwd = repo_path; --diff implies --fix-only and prints the would-be patch
#    to stdout instead of writing it - confirmed empirically: the file on disk
#    is byte-identical before and after this call)
#
# Example stdout (one unused-import violation):
#   --- app.py
#   +++ app.py
#   @@ -1,4 +1,3 @@
#   -import os
#    import subprocess
#   ...
#   Would fix 1 error.
#
# Output: the diff text (trailing "Would fix N error(s)." summary line kept -
#         it's informative, not noise, when shown to a reviewer), or None if
#         ruff has no fix for this rule/file (empty stdout) or ruff isn't
#         installed/times out.
def _ruff_autofix_diff(finding: AggregatedFinding, repo_path: str, timeout: int) -> str | None:
    rule_code = finding.raw_by_tool.get("ruff", {}).get("code")
    if not rule_code:
        return None

    try:
        proc = subprocess.run(
            ["ruff", "check", "--fix", "--diff", "--select", rule_code, finding.file],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as e:
        logger.warning("ruff autofix preview unavailable for %s: %s", finding.file, e)
        return None

    if proc.returncode not in (0, 1):
        logger.warning("ruff autofix preview exited %d for %s", proc.returncode, finding.file)
        return None

    return proc.stdout.strip() or None


# Input:  finding.raw_by_tool["semgrep"]["extra"]["fix"]="False"  (semgrep's own
#         suggested replacement snippet for a `shell=True` finding)
#
# No subprocess call needed - semgrep's `extra.fix` field, when present, is
# already the suggested replacement text captured in the original scan JSON.
#
# Output: "False", or None if semgrep didn't include a `fix` field for this finding
def _semgrep_autofix_diff(finding: AggregatedFinding) -> str | None:
    return finding.raw_by_tool.get("semgrep", {}).get("extra", {}).get("fix") or None


# Input:  an AggregatedFinding with source_tools=["ruff"] or ["semgrep"] (or both)
#
# Step: try each tool this finding came from, in order, for a deterministic fix.
#       Both paths are read-only - neither ever mutates the repo working tree.
#
# Output: the diff/replacement text, or None if no tool-level autofix exists
#         for this finding (caller falls back to the LLM path).
def get_tool_autofix(finding: AggregatedFinding, repo_path: str, timeout: int) -> str | None:
    if "ruff" in finding.source_tools:
        diff = _ruff_autofix_diff(finding, repo_path, timeout)
        if diff:
            return diff
    if "semgrep" in finding.source_tools:
        return _semgrep_autofix_diff(finding)
    return None
