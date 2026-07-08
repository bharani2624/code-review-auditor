import json
import subprocess

from auditor.logging_utils import get_logger
from auditor.models.findings import Finding, ToolRunResult

logger = get_logger("auditor.tools.eslint")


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

    findings = [
        Finding(
            file=file_result["filePath"],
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
