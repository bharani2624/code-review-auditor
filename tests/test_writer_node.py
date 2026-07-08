from unittest.mock import MagicMock, patch

from auditor.models.report import FindingExplanation, WriterOutput
from auditor.nodes.writer_node import writer_node

_FINDING_RUFF = {
    "id": "app.py:1:F401",
    "file": "app.py",
    "line": 1,
    "severity": "warning",
    "message": "`os` imported but unused",
    "source_tools": ["ruff"],
    "confidence": 0.5,
    "category": "style",
    "raw_by_tool": {"ruff": {"code": "F401"}},
}
_FINDING_SEMGREP = {
    "id": "app.py:10:sec-rule",
    "file": "app.py",
    "line": 10,
    "severity": "error",
    "message": "dangerous subprocess call",
    "source_tools": ["semgrep"],
    "confidence": 0.9,
    "category": "security",
    "raw_by_tool": {"semgrep": {}},
}

_FIX_TOOL_AUTOFIX = {
    "finding_id": "app.py:1:F401",
    "suggestion_source": "tool_autofix",
    "diff_text": "--- app.py\n+++ app.py\n-import os\n",
    "confidence": None,
    "reason": None,
}
_FIX_NONE = {
    "finding_id": "app.py:10:sec-rule",
    "suggestion_source": "none",
    "diff_text": None,
    "confidence": None,
    "reason": "no tool autofix available and LLM call failed: boom",
}


def _mock_get_llm():
    mock_llm = MagicMock()
    mock_llm.with_structured_output.return_value = MagicMock()
    return mock_llm


@patch("auditor.nodes.writer_node.invoke_structured_with_retry")
@patch("auditor.nodes.writer_node.get_llm")
def test_writer_renders_sections_with_fix_labels(mock_get_llm, mock_invoke):
    mock_get_llm.return_value = _mock_get_llm()
    mock_invoke.return_value = WriterOutput(
        summary="Two findings, one security-related.",
        explanations=[
            FindingExplanation(finding_id="app.py:1:F401", explanation="Remove the unused import."),
            FindingExplanation(
                finding_id="app.py:10:sec-rule", explanation="Avoid shell=True with untrusted input."
            ),
        ],
    )

    state = {
        "aggregated_findings": [_FINDING_RUFF, _FINDING_SEMGREP],
        "fix_suggestions": [_FIX_TOOL_AUTOFIX, _FIX_NONE],
    }
    result = writer_node(state)
    report = result["report_markdown"]

    assert "Two findings, one security-related." in report
    # worst severity (error) should be sorted first
    assert report.index("app.py:10 —") < report.index("app.py:1 —")
    assert "✓ deterministic fix" in report
    assert "--- app.py" in report
    assert "no suggested fix" in report
    assert "no tool autofix available" in report
    assert "Remove the unused import." in report


@patch("auditor.nodes.writer_node.invoke_structured_with_retry")
@patch("auditor.nodes.writer_node.get_llm")
def test_writer_falls_back_on_llm_failure(mock_get_llm, mock_invoke):
    mock_get_llm.return_value = _mock_get_llm()
    mock_invoke.side_effect = RuntimeError("LLM unavailable")

    state = {"aggregated_findings": [_FINDING_RUFF], "fix_suggestions": []}
    result = writer_node(state)
    report = result["report_markdown"]

    assert "1 finding(s) across 1 file(s). Worst severity: warning." in report
    assert "`os` imported but unused" in report
    assert "no suggested fix" in report  # no matching FixSuggestion at all


@patch("auditor.nodes.writer_node.invoke_structured_with_retry")
@patch("auditor.nodes.writer_node.get_llm")
def test_writer_injects_fallback_for_omitted_explanation(mock_get_llm, mock_invoke):
    mock_get_llm.return_value = _mock_get_llm()
    mock_invoke.return_value = WriterOutput(summary="One finding.", explanations=[])

    state = {"aggregated_findings": [_FINDING_RUFF], "fix_suggestions": []}
    result = writer_node(state)

    # contract enforcement falls back to the finding's own message
    assert "`os` imported but unused" in result["report_markdown"]


def test_writer_handles_no_findings():
    result = writer_node({"aggregated_findings": [], "fix_suggestions": []})
    assert result["report_markdown"] == "# Code Review Report\n\nNo findings."
