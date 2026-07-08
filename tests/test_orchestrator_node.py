from unittest.mock import MagicMock, patch

from auditor.models.batch import OrchestratorOutput, TaskSpec
from auditor.nodes.orchestrator_node import orchestrator_node

_STATE = {
    "diff_result": {
        "repo_path": "/tmp/fake_repo",
        "base_ref": "main",
        "head_ref": "feature",
        "changed_files": [
            {
                "path": "app.py",
                "change_type": "modified",
                "language": "python",
                "added_lines": [1],
                "removed_lines": [],
                "is_binary": False,
            }
        ],
    }
}


def _mock_get_llm():
    mock_llm = MagicMock()
    mock_llm.with_structured_output.return_value = MagicMock()
    return mock_llm


@patch("auditor.nodes.orchestrator_node.invoke_structured_with_retry")
@patch("auditor.nodes.orchestrator_node.get_llm")
def test_orchestrator_happy_path(mock_get_llm, mock_invoke):
    mock_get_llm.return_value = _mock_get_llm()
    mock_invoke.return_value = OrchestratorOutput(
        done=True,
        tasks=[
            TaskSpec(sub_agent="static_analysis", task='Run on these files: ["app.py"]'),
            TaskSpec(sub_agent="security_scan", task='Run on these files: ["app.py"]'),
            TaskSpec(sub_agent="git_history", task='Run on these files: ["app.py"] with these added line ranges: {"app.py": [1]}'),
        ],
        execution="parallel",
    )

    result = orchestrator_node(_STATE)
    batch = result["current_batch"]

    assert batch["done"] is True
    assert {t["sub_agent"] for t in batch["tasks"]} == {
        "static_analysis",
        "security_scan",
        "git_history",
    }


@patch("auditor.nodes.orchestrator_node.invoke_structured_with_retry")
@patch("auditor.nodes.orchestrator_node.get_llm")
def test_orchestrator_falls_back_on_llm_failure(mock_get_llm, mock_invoke):
    mock_get_llm.return_value = _mock_get_llm()
    mock_invoke.side_effect = RuntimeError("LLM unavailable")

    result = orchestrator_node(_STATE)
    batch = result["current_batch"]

    assert batch["done"] is True
    assert len(batch["tasks"]) == 3
    assert {t["sub_agent"] for t in batch["tasks"]} == {
        "static_analysis",
        "security_scan",
        "git_history",
    }
    for task in batch["tasks"]:
        assert "app.py" in task["task"]


@patch("auditor.nodes.orchestrator_node.invoke_structured_with_retry")
@patch("auditor.nodes.orchestrator_node.get_llm")
def test_orchestrator_injects_fallback_for_omitted_sub_agent(mock_get_llm, mock_invoke):
    mock_get_llm.return_value = _mock_get_llm()
    mock_invoke.return_value = OrchestratorOutput(
        done=True,
        tasks=[TaskSpec(sub_agent="static_analysis", task='Run on these files: ["app.py"]')],
        execution="parallel",
    )

    result = orchestrator_node(_STATE)
    batch = result["current_batch"]

    sub_agents = {t["sub_agent"] for t in batch["tasks"]}
    assert sub_agents == {"static_analysis", "security_scan", "git_history"}
