import json
import os
import subprocess

from auditor.logging_utils import get_logger
from auditor.models.findings import Finding, ToolRunResult

logger = get_logger("auditor.tools.eslint")


# Input:  file_paths=["app.js"], repo_path="/Users/abd/my-app", timeout=30
#
# Command used:
#   eslint --format json app.js
#   (cwd = repo_path)
#
# Example stdout (one unused-var violation):
#   [{"filePath":"/Users/abd/my-app/app.js","messages":[
#      {"ruleId":"no-unused-vars","severity":2,"message":"'x' is defined but never used.",
#       "line":1,"column":5,...}], "errorCount":1, ...}]
#
# Exit codes treated as success: 0 (clean) or 1 (lint problems found).
#
# Output: ToolRunResult(ok=True, findings=[Finding(file=".../app.js", line=1,
#         rule_id="no-unused-vars", source_tool="eslint", severity="error", ...)])
def run_eslint(file_paths: list[str], repo_path: str, timeout: int) -> ToolRunResult:
    if not file_paths:
        return ToolRunResult(ok=True, skipped_reason="no js/ts files")

    logger.info("running eslint on %d file(s): %s", len(file_paths), file_paths)

    try:
        proc = subprocess.run(
            ["eslint", "--format", "json", *file_paths],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        logger.error("eslint not installed; skipping static analysis")
        return ToolRunResult(ok=False, skipped_reason="eslint not installed")
    except subprocess.TimeoutExpired:
        logger.error("eslint timed out after %ds", timeout)
        return ToolRunResult(ok=False, skipped_reason="timeout")

    # eslint exits 1 when it finds lint problems - that's success, not failure.
    if proc.returncode not in (0, 1):
        logger.error("eslint exited %d: %s", proc.returncode, proc.stderr[:500])
        return ToolRunResult(
            ok=False,
            skipped_reason=f"eslint exit code {proc.returncode}",
            raw_stdout=proc.stdout,
            exit_code=proc.returncode,
        )

    try:
        raw = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        logger.error("eslint produced non-JSON output")
        return ToolRunResult(ok=False, skipped_reason="malformed eslint JSON", raw_stdout=proc.stdout)

    # Nested list-comp: outer loop = one file result, inner = each message in that file.
    # Severity: eslint uses 2=error, 1=warning → we map 2 → "error", else → "warning".
    #
    # eslint's JSON output reports absolute filePath regardless of cwd (same
    # behavior as ruff's "filename") - normalize to repo-relative so file paths
    # match across tools for the aggregator's cross-tool dedup.
    # Input:  file_result["filePath"] = "/Users/abd/my-app/app.js", repo_path="/Users/abd/my-app"
    # Output: "app.js"
    findings = [
        Finding(
            file=(
                os.path.relpath(file_result["filePath"], repo_path)
                if os.path.isabs(file_result["filePath"])
                else file_result["filePath"]
            ),
            line=message["line"],
            column=message["column"],
            rule_id=message.get("ruleId"),
            message=message["message"],
            severity="error" if message.get("severity") == 2 else "warning",
            source_tool="eslint",
            raw=message,
        )
        for file_result in raw
        for message in file_result.get("messages", [])
    ]
    logger.info("eslint found %d issue(s) across %d file(s)", len(findings), len(file_paths))
    return ToolRunResult(ok=True, findings=findings, raw_stdout=proc.stdout, exit_code=proc.returncode)
