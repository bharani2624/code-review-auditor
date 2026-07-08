import json
import subprocess
from unittest.mock import patch

from auditor.tools.semgrep_tool import run_semgrep


def _fake_run(returncode, stdout):
    def _inner(*args, **kwargs):
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr="")

    return _inner


def test_run_semgrep_parses_findings():
    semgrep_json = json.dumps(
        {
            "results": [
                {
                    "path": "app.py",
                    "check_id": "python.lang.security.dangerous-subprocess-use",
                    "start": {"line": 3, "col": 1},
                    "end": {"line": 3, "col": 40},
                    "extra": {"message": "Dangerous subprocess call", "severity": "ERROR"},
                }
            ],
            "errors": [],
        }
    )
    with patch("subprocess.run", side_effect=_fake_run(0, semgrep_json)):
        result = run_semgrep(["app.py"], "/tmp/fake_repo", timeout=60)

    assert result.ok is True
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.rule_id == "python.lang.security.dangerous-subprocess-use"
    assert finding.file == "app.py"
    assert finding.line == 3
    assert finding.severity == "error"
    assert finding.source_tool == "semgrep"
    assert finding.raw["check_id"] == "python.lang.security.dangerous-subprocess-use"


def test_run_semgrep_no_files_returns_empty():
    result = run_semgrep([], "/tmp/fake_repo", timeout=60)
    assert result.ok is True
    assert result.findings == []
    assert result.skipped_reason == "no files to scan"


def test_run_semgrep_not_installed():
    with patch("subprocess.run", side_effect=FileNotFoundError()):
        result = run_semgrep(["app.py"], "/tmp/fake_repo", timeout=60)
    assert result.ok is False
    assert result.skipped_reason == "semgrep not installed"


def test_run_semgrep_timeout():
    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="semgrep", timeout=1)):
        result = run_semgrep(["app.py"], "/tmp/fake_repo", timeout=1)
    assert result.ok is False
    assert result.skipped_reason == "timeout"


def test_run_semgrep_malformed_json():
    with patch("subprocess.run", side_effect=_fake_run(0, "not json")):
        result = run_semgrep(["app.py"], "/tmp/fake_repo", timeout=60)
    assert result.ok is False
    assert result.skipped_reason == "malformed semgrep JSON"


def test_run_semgrep_bad_exit_code():
    with patch("subprocess.run", side_effect=_fake_run(2, "")):
        result = run_semgrep(["app.py"], "/tmp/fake_repo", timeout=60)
    assert result.ok is False
    assert result.skipped_reason == "semgrep exit code 2"
