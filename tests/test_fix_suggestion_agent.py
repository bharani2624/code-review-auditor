from unittest.mock import patch

from auditor.models.findings import FixSuggestion
from auditor.workers.fix_suggestion_agent import fix_suggestion_agent_node

_STATE = {
    "repo_path": "/tmp/fake_repo",
    "aggregated_findings": [
        {
            "id": "app.py:1:F401",
            "file": "app.py",
            "line": 1,
            "severity": "warning",
            "message": "unused import",
            "source_tools": ["ruff"],
            "confidence": 0.5,
            "category": "style",
            "raw_by_tool": {"ruff": {"code": "F401"}},
        },
        {
            "id": "app.py:10:sec-rule",
            "file": "app.py",
            "line": 10,
            "severity": "error",
            "message": "dangerous call",
            "source_tools": ["semgrep"],
            "confidence": 0.6,
            "category": "security",
            "raw_by_tool": {"semgrep": {"extra": {"message": "no fix field here"}}},
        },
    ],
}


@patch("auditor.workers.fix_suggestion_agent.suggest_fix_llm")
@patch("auditor.workers.fix_suggestion_agent.get_tool_autofix")
def test_routes_to_tool_autofix_when_available(mock_autofix, mock_llm):
    mock_autofix.side_effect = lambda finding, *a, **k: (
        "--- diff ---" if finding.id == "app.py:1:F401" else None
    )
    mock_llm.return_value = FixSuggestion(
        finding_id="app.py:10:sec-rule", suggestion_source="llm_suggested", diff_text="fix"
    )

    result = fix_suggestion_agent_node(_STATE)
    by_id = {s["finding_id"]: s for s in result["fix_suggestions"]}

    assert by_id["app.py:1:F401"]["suggestion_source"] == "tool_autofix"
    assert by_id["app.py:1:F401"]["diff_text"] == "--- diff ---"
    mock_llm.assert_called_once()  # only called for the finding with no autofix


@patch("auditor.workers.fix_suggestion_agent.suggest_fix_llm")
@patch("auditor.workers.fix_suggestion_agent.get_tool_autofix")
def test_falls_back_to_llm_when_no_autofix(mock_autofix, mock_llm):
    mock_autofix.return_value = None
    mock_llm.return_value = FixSuggestion(
        finding_id="app.py:10:sec-rule",
        suggestion_source="llm_suggested",
        diff_text="use shell=False",
        confidence=0.8,
    )

    result = fix_suggestion_agent_node(_STATE)
    by_id = {s["finding_id"]: s for s in result["fix_suggestions"]}

    assert by_id["app.py:10:sec-rule"]["suggestion_source"] == "llm_suggested"
    assert by_id["app.py:10:sec-rule"]["diff_text"] == "use shell=False"


@patch("auditor.workers.fix_suggestion_agent.suggest_fix_llm")
@patch("auditor.workers.fix_suggestion_agent.get_tool_autofix")
def test_both_paths_failing_yields_none_without_crash(mock_autofix, mock_llm):
    mock_autofix.return_value = None
    mock_llm.side_effect = RuntimeError("GEMINI_API_KEY is not set")

    result = fix_suggestion_agent_node(_STATE)

    assert len(result["fix_suggestions"]) == 2
    for suggestion in result["fix_suggestions"]:
        assert suggestion["suggestion_source"] == "none"
        assert suggestion["diff_text"] is None
        assert suggestion["reason"]


@patch("auditor.workers.fix_suggestion_agent.get_tool_autofix")
def test_autofix_exception_falls_back_to_llm(mock_autofix):
    mock_autofix.side_effect = RuntimeError("boom")
    with patch(
        "auditor.workers.fix_suggestion_agent.suggest_fix_llm",
        return_value=FixSuggestion(
            finding_id="app.py:1:F401", suggestion_source="llm_suggested", diff_text="fixed"
        ),
    ):
        result = fix_suggestion_agent_node(
            {"repo_path": "/tmp/fake_repo", "aggregated_findings": [_STATE["aggregated_findings"][0]]}
        )

    assert result["fix_suggestions"][0]["suggestion_source"] == "llm_suggested"


def test_no_findings_returns_empty_list():
    result = fix_suggestion_agent_node({"repo_path": "/tmp/fake_repo", "aggregated_findings": []})
    assert result["fix_suggestions"] == []
