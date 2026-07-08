import json
import os
import subprocess

from auditor.logging_utils import get_logger
from auditor.models.findings import Finding, ToolRunResult

logger = get_logger("auditor.tools.ruff")


# Input:  file_paths=["app.py"], repo_path="/Users/abd/my-app", timeout=30
#
# Command used:
#   ruff check --output-format=json app.py
#   (cwd = repo_path)
#
# Example stdout (one unused-import violation):
#   [{"filename":"/Users/abd/my-app/app.py","location":{"row":1,"column":8},
#     "end_location":{"row":1,"column":10},"code":"F401",
#     "message":"`os` imported but unused",...}]
#
# Exit codes treated as success: 0 (clean) or 1 (violations found).
# Anything else → ToolRunResult(ok=False, skipped_reason="ruff exit code N").
#
# Output: ToolRunResult(ok=True, findings=[Finding(file="app.py", line=1,
#         rule_id="F401", source_tool="ruff", severity="warning", ...)])
def run_ruff(file_paths: list[str], repo_path: str, timeout: int) -> ToolRunResult:
    if not file_paths:
        return ToolRunResult(ok=True, skipped_reason="no python files")

    logger.info("running ruff on %d file(s): %s", len(file_paths), file_paths)

    try:
        proc = subprocess.run(
            ["ruff", "check", "--output-format=json", *file_paths],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        logger.error("ruff not installed; skipping static analysis")
        return ToolRunResult(ok=False, skipped_reason="ruff not installed")
    except subprocess.TimeoutExpired:
        logger.error("ruff timed out after %ds", timeout)
        return ToolRunResult(ok=False, skipped_reason="timeout")

    # ruff exits 1 when it finds violations - that's success, not failure.
    if proc.returncode not in (0, 1):
        logger.error("ruff exited %d: %s", proc.returncode, proc.stderr[:500])
        return ToolRunResult(
            ok=False,
            skipped_reason=f"ruff exit code {proc.returncode}",
            raw_stdout=proc.stdout,
            exit_code=proc.returncode,
        )

    try:
        raw = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        logger.error("ruff produced non-JSON output")
        return ToolRunResult(ok=False, skipped_reason="malformed ruff JSON", raw_stdout=proc.stdout)

    findings = [
        Finding(
            # ruff's JSON output reports absolute paths regardless of cwd;
            # normalize to repo-relative so file paths match across tools
            # (semgrep, git history) for the aggregator's cross-tool dedup.
            #
            # Input:  item["filename"] = "/Users/abd/my-app/app.py", repo_path="/Users/abd/my-app"
            # Output: "app.py"
            file=(
                os.path.relpath(item["filename"], repo_path)
                if os.path.isabs(item["filename"])
                else item["filename"]
            ),
            line=item["location"]["row"],
            column=item["location"]["column"],
            rule_id=item["code"],
            message=item["message"],
            # E* codes (pycodestyle errors) → "error"; everything else → "warning"
            # e.g. "E501" → error, "F401" → warning
            severity="error" if (item.get("code") or "").startswith("E") else "warning",
            source_tool="ruff",
            raw=item,
        )
        for item in raw
    ]
    logger.info("ruff found %d issue(s) across %d file(s)", len(findings), len(file_paths))
    return ToolRunResult(ok=True, findings=findings, raw_stdout=proc.stdout, exit_code=proc.returncode)
