import json
import subprocess

from auditor.logging_utils import get_logger
from auditor.models.findings import RuffFinding, RuffRunResult

logger = get_logger("auditor.tools.ruff")


def run_ruff(file_paths: list[str], repo_path: str, timeout: int) -> RuffRunResult:
    if not file_paths:
        return RuffRunResult(ok=True, skipped_reason="no python files")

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
        return RuffRunResult(ok=False, skipped_reason="ruff not installed")
    except subprocess.TimeoutExpired:
        logger.error("ruff timed out after %ds", timeout)
        return RuffRunResult(ok=False, skipped_reason="timeout")

    # ruff exits 1 when it finds violations - that's success, not failure.
    if proc.returncode not in (0, 1):
        logger.error("ruff exited %d: %s", proc.returncode, proc.stderr[:500])
        return RuffRunResult(
            ok=False,
            skipped_reason=f"ruff exit code {proc.returncode}",
            raw_stdout=proc.stdout,
            exit_code=proc.returncode,
        )

    try:
        raw = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        logger.error("ruff produced non-JSON output")
        return RuffRunResult(ok=False, skipped_reason="malformed ruff JSON", raw_stdout=proc.stdout)

    findings = [
        RuffFinding(
            file=item["filename"],
            line=item["location"]["row"],
            column=item["location"]["column"],
            rule_code=item["code"],
            message=item["message"],
            severity="error" if (item.get("code") or "").startswith("E") else "warning",
            raw=item,
        )
        for item in raw
    ]
    logger.info("ruff found %d issue(s) across %d file(s)", len(findings), len(file_paths))
    return RuffRunResult(ok=True, findings=findings, raw_stdout=proc.stdout, exit_code=proc.returncode)
