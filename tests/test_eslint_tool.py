import json
import subprocess
from unittest.mock import patch

from auditor.tools.eslint_tool import run_eslint


def _fake_run(returncode, stdout):
    def _inner(*args, **kwargs):
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr="")

    return _inner


def test_run_eslint_parses_findings():
    eslint_json = json.dumps(
        [
            {
                "filePath": "app.js",
                "messages": [
                    {
                        "ruleId": "no-unused-vars",
                        "severity": 1,
                        "message": "'unusedVar' is assigned a value but never used.",
                        "line": 1,
                        "column": 7,
                    }
                ],
            }
        ]
    )
    with patch("subprocess.run", side_effect=_fake_run(1, eslint_json)):
        result = run_eslint(["app.js"], "/tmp/fake_repo", timeout=30)

    assert result.ok is True
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.rule_id == "no-unused-vars"
    assert finding.file == "app.js"
    assert finding.line == 1
    assert finding.severity == "warning"
    assert finding.source_tool == "eslint"
    assert finding.raw["ruleId"] == "no-unused-vars"


def test_run_eslint_normalizes_absolute_filepath_to_relative():
    eslint_json = json.dumps(
        [
            {
                "filePath": "/tmp/fake_repo/app.js",
                "messages": [
                    {
                        "ruleId": "no-unused-vars",
                        "severity": 1,
                        "message": "'unusedVar' is assigned a value but never used.",
                        "line": 1,
                        "column": 7,
                    }
                ],
            }
        ]
    )
    with patch("subprocess.run", side_effect=_fake_run(1, eslint_json)):
        result = run_eslint(["app.js"], "/tmp/fake_repo", timeout=30)

    assert result.findings[0].file == "app.js"


def test_run_eslint_no_files_returns_empty():
    result = run_eslint([], "/tmp/fake_repo", timeout=30)
    assert result.ok is True
    assert result.findings == []
    assert result.skipped_reason == "no js/ts files"


def test_run_eslint_not_installed():
    with patch("subprocess.run", side_effect=FileNotFoundError()):
        result = run_eslint(["app.js"], "/tmp/fake_repo", timeout=30)
    assert result.ok is False
    assert result.skipped_reason == "eslint not installed"


def test_run_eslint_timeout():
    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="eslint", timeout=1)):
        result = run_eslint(["app.js"], "/tmp/fake_repo", timeout=1)
    assert result.ok is False
    assert result.skipped_reason == "timeout"


def test_run_eslint_malformed_json():
    with patch("subprocess.run", side_effect=_fake_run(0, "not json")):
        result = run_eslint(["app.js"], "/tmp/fake_repo", timeout=30)
    assert result.ok is False
    assert result.skipped_reason == "malformed eslint JSON"
