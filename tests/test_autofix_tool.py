import subprocess
from unittest.mock import patch

from auditor.models.findings import AggregatedFinding
from auditor.tools.autofix_tool import get_tool_autofix


def _finding(source_tools, raw_by_tool, file="app.py", line=1):
    return AggregatedFinding(
        id=f"{file}:{line}:x",
        file=file,
        line=line,
        message="issue",
        source_tools=source_tools,
        raw_by_tool=raw_by_tool,
    )


def _fake_run(returncode, stdout):
    def _inner(*args, **kwargs):
        return subprocess.CompletedProcess(args, returncode, stdout=stdout, stderr="")

    return _inner


def test_ruff_autofix_returns_diff_and_never_writes(tmp_path):
    app_py = tmp_path / "app.py"
    app_py.write_text("import os\n\n\ndef add(a, b):\n    return a + b\n")
    original_contents = app_py.read_text()

    finding = _finding(["ruff"], {"ruff": {"code": "F401"}})
    canned_diff = "--- app.py\n+++ app.py\n@@ -1,4 +1,3 @@\n-import os\n \n \n"

    with patch("subprocess.run", side_effect=_fake_run(1, canned_diff + "\nWould fix 1 error.")):
        diff = get_tool_autofix(finding, str(tmp_path), timeout=30)

    assert diff is not None
    assert "import os" in diff
    # the autofix preview must never mutate the working tree
    assert app_py.read_text() == original_contents


def test_ruff_autofix_returns_none_when_no_fix_available():
    finding = _finding(["ruff"], {"ruff": {"code": "E501"}})
    with patch("subprocess.run", side_effect=_fake_run(0, "")):
        diff = get_tool_autofix(finding, "/tmp/fake_repo", timeout=30)
    assert diff is None


def test_ruff_autofix_returns_none_when_ruff_not_installed():
    finding = _finding(["ruff"], {"ruff": {"code": "F401"}})
    with patch("subprocess.run", side_effect=FileNotFoundError()):
        diff = get_tool_autofix(finding, "/tmp/fake_repo", timeout=30)
    assert diff is None


def test_semgrep_autofix_uses_extra_fix_field():
    finding = _finding(
        ["semgrep"],
        {"semgrep": {"extra": {"fix": "subprocess.run(cmd, shell=False)"}}},
    )
    diff = get_tool_autofix(finding, "/tmp/fake_repo", timeout=30)
    assert diff == "subprocess.run(cmd, shell=False)"


def test_semgrep_autofix_returns_none_without_fix_field():
    finding = _finding(["semgrep"], {"semgrep": {"extra": {"message": "no fix here"}}})
    diff = get_tool_autofix(finding, "/tmp/fake_repo", timeout=30)
    assert diff is None


def test_ruff_tried_before_semgrep_when_both_present(tmp_path):
    finding = _finding(
        ["ruff", "semgrep"],
        {
            "ruff": {"code": "F401"},
            "semgrep": {"extra": {"fix": "should not be used"}},
        },
    )
    canned_diff = "--- app.py\n+++ app.py\n@@ -1,4 +1,3 @@\n-import os\n"
    with patch("subprocess.run", side_effect=_fake_run(1, canned_diff)):
        diff = get_tool_autofix(finding, str(tmp_path), timeout=30)
    assert diff == canned_diff.strip()
