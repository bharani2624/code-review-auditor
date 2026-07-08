import json
import subprocess
from unittest.mock import patch

from auditor.tools.ruff_tool import run_ruff


def _fake_run(returncode, stdout):
    def _inner(*args, **kwargs):
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr="")

    return _inner


def test_run_ruff_parses_findings():
    ruff_json = json.dumps(
        [
            {
                "filename": "app.py",
                "location": {"row": 1, "column": 1},
                "code": "F401",
                "message": "`os` imported but unused",
            }
        ]
    )
    with patch("subprocess.run", side_effect=_fake_run(1, ruff_json)):
        result = run_ruff(["app.py"], "/tmp/fake_repo", timeout=30)

    assert result.ok is True
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.rule_id == "F401"
    assert finding.file == "app.py"
    assert finding.line == 1
    assert finding.source_tool == "ruff"
    assert finding.raw["code"] == "F401"


def test_run_ruff_normalizes_absolute_filename_to_relative():
    ruff_json = json.dumps(
        [
            {
                "filename": "/tmp/fake_repo/app.py",
                "location": {"row": 1, "column": 1},
                "code": "F401",
                "message": "`os` imported but unused",
            }
        ]
    )
    with patch("subprocess.run", side_effect=_fake_run(1, ruff_json)):
        result = run_ruff(["app.py"], "/tmp/fake_repo", timeout=30)

    assert result.findings[0].file == "app.py"


def test_run_ruff_no_files_returns_empty():
    result = run_ruff([], "/tmp/fake_repo", timeout=30)
    assert result.ok is True
    assert result.findings == []
    assert result.skipped_reason == "no python files"


def test_run_ruff_not_installed():
    with patch("subprocess.run", side_effect=FileNotFoundError()):
        result = run_ruff(["app.py"], "/tmp/fake_repo", timeout=30)
    assert result.ok is False
    assert result.skipped_reason == "ruff not installed"


def test_run_ruff_timeout():
    with patch("subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="ruff", timeout=1)):
        result = run_ruff(["app.py"], "/tmp/fake_repo", timeout=1)
    assert result.ok is False
    assert result.skipped_reason == "timeout"


def test_run_ruff_malformed_json():
    with patch("subprocess.run", side_effect=_fake_run(0, "not json")):
        result = run_ruff(["app.py"], "/tmp/fake_repo", timeout=30)
    assert result.ok is False
    assert result.skipped_reason == "malformed ruff JSON"
