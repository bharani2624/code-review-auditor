import json
import subprocess

from auditor.logging_utils import get_logger
from auditor.models.findings import Finding, ToolRunResult

logger = get_logger("auditor.tools.semgrep")

_SEVERITY_MAP = {"ERROR": "error", "WARNING": "warning", "INFO": "info"}


# Input:  file_paths=["app.py"], repo_path="/Users/abd/my-app", timeout=60
#
# Command used:
#   semgrep --config=p/security-audit --json app.py
#   (cwd = repo_path)
#   `p/security-audit` is Semgrep's hosted security-audit ruleset.
#
# Example stdout (one finding):
#   {"results":[{
#      "check_id":"python.lang.security.audit.dangerous-system-call...",
#      "path":"app.py","start":{"line":12,"col":5},
#      "extra":{"message":"Detected system call...","severity":"WARNING"}
#   }], "errors":[]}
#
# Exit codes treated as success: 0 or 1 (depends on whether --error was passed;
# without --error, findings still exit 0).
#
# Output: ToolRunResult(ok=True, findings=[Finding(file="app.py", line=12,
#         rule_id="python.lang.security...", source_tool="semgrep", ...)])
def run_semgrep(file_paths: list[str], repo_path: str, timeout: int) -> ToolRunResult:
    if not file_paths:
        return ToolRunResult(ok=True, skipped_reason="no files to scan")

    logger.info("running semgrep on %d file(s): %s", len(file_paths), file_paths)

    try:
        proc = subprocess.run(
            ["semgrep", "--config=p/security-audit", "--json", *file_paths],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        logger.error("semgrep not installed; skipping security scan")
        return ToolRunResult(ok=False, skipped_reason="semgrep not installed")
    except subprocess.TimeoutExpired:
        logger.error("semgrep timed out after %ds", timeout)
        return ToolRunResult(ok=False, skipped_reason="timeout")

    # semgrep's exit-code-on-findings behavior depends on whether --error was passed;
    # without it semgrep exits 0 even with findings, so accept both 0 and 1 as success.
    if proc.returncode not in (0, 1):
        logger.error("semgrep exited %d: %s", proc.returncode, proc.stderr[:500])
        return ToolRunResult(
            ok=False,
            skipped_reason=f"semgrep exit code {proc.returncode}",
            raw_stdout=proc.stdout,
            exit_code=proc.returncode,
        )

    try:
        # Semgrep wraps results in an object ({"results":[...]}), unlike ruff/eslint
        # which emit a bare list — hence "or {}".
        raw = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        logger.error("semgrep produced non-JSON output")
        return ToolRunResult(ok=False, skipped_reason="malformed semgrep JSON", raw_stdout=proc.stdout)

    scan_errors = raw.get("errors") or []
    if scan_errors:
        logger.warning("semgrep reported %d per-rule scan error(s)", len(scan_errors))

    findings = [
        Finding(
            file=result["path"],
            line=result["start"]["line"],
            column=result["start"]["col"],
            rule_id=result["check_id"],
            message=result.get("extra", {}).get("message", ""),
            # Map Semgrep's UPPER severity strings onto our lowercase Literal
            severity=_SEVERITY_MAP.get(result.get("extra", {}).get("severity", ""), "warning"),
            source_tool="semgrep",
            raw=result,
        )
        for result in raw.get("results", [])
    ]
    logger.info("semgrep found %d issue(s) across %d file(s)", len(findings), len(file_paths))
    return ToolRunResult(ok=True, findings=findings, raw_stdout=proc.stdout, exit_code=proc.returncode)
