from unittest.mock import MagicMock, patch

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from auditor.nodes.run_batch_node import run_batch_node


def _stub_worker(messages):
    graph = MagicMock()
    graph.invoke.return_value = {"messages": messages}
    return graph


def _base_state(tasks, execution="parallel"):
    return {
        "repo_path": "/tmp/fake_repo",
        "current_batch": {
            "done": True,
            "execution": execution,
            "notes": [],
            "tasks": tasks,
        },
    }


@patch("auditor.nodes.run_batch_node.get_worker_graph")
def test_run_batch_extracts_tool_findings_not_llm_prose(mock_get_worker_graph):
    static_messages = [
        HumanMessage(content='Run on these files: ["app.py"]'),
        AIMessage(
            content="",
            tool_calls=[{"name": "static_analysis_tool", "args": {"file_paths": ["app.py"]}, "id": "1"}],
        ),
        ToolMessage(
            content=(
                '{"findings": [{"file": "app.py", "line": 1, "column": 1, "rule_id": "F401", '
                '"message": "unused import", "severity": "warning", "source_tool": "ruff", "raw": {}}], '
                '"errors": []}'
            ),
            tool_call_id="1",
        ),
        AIMessage(content="Found one unused import issue."),
    ]
    security_messages = [
        HumanMessage(content='Run on these files: ["app.py"]'),
        AIMessage(
            content="",
            tool_calls=[{"name": "security_scan_tool", "args": {"file_paths": ["app.py"]}, "id": "2"}],
        ),
        ToolMessage(content='{"findings": [], "errors": []}', tool_call_id="2"),
        AIMessage(content="No tool findings, but I suspect there's a SQL injection here anyway."),
    ]

    def _side_effect(sub_agent, repo_path, timeout):
        return _stub_worker(static_messages if sub_agent == "static_analysis" else security_messages)

    mock_get_worker_graph.side_effect = _side_effect

    state = _base_state(
        [
            {"sub_agent": "static_analysis", "task": 'Run on these files: ["app.py"]'},
            {"sub_agent": "security_scan", "task": 'Run on these files: ["app.py"]'},
        ]
    )

    result = run_batch_node(state)
    batch = result["completed_batches"][0]
    by_agent = {r["sub_agent"]: r for r in batch}

    assert len(by_agent["static_analysis"]["tool_findings"]) == 1
    assert by_agent["static_analysis"]["tool_findings"][0]["rule_id"] == "F401"

    # The security sub-agent's final prose hallucinates a finding that never
    # came from a ToolMessage payload - it must NOT leak into tool_findings.
    assert by_agent["security_scan"]["tool_findings"] == []
    assert by_agent["security_scan"]["error"] is None


@patch("auditor.nodes.run_batch_node.get_worker_graph")
def test_run_batch_records_error_when_sub_agent_never_calls_tool(mock_get_worker_graph):
    mock_get_worker_graph.return_value = _stub_worker(
        [HumanMessage(content="task"), AIMessage(content="I decided not to check.")]
    )

    state = _base_state([{"sub_agent": "git_history", "task": "task"}])
    result = run_batch_node(state)

    task_result = result["completed_batches"][0][0]
    assert task_result["tool_findings"] == []
    assert "never called its tool" in task_result["error"]


@patch("auditor.nodes.run_batch_node.get_worker_graph")
def test_run_batch_handles_worker_exception(mock_get_worker_graph):
    mock_get_worker_graph.side_effect = RuntimeError("GEMINI_API_KEY is not set")

    state = _base_state([{"sub_agent": "static_analysis", "task": "task"}])
    result = run_batch_node(state)

    task_result = result["completed_batches"][0][0]
    assert task_result["tool_findings"] == []
    assert "GEMINI_API_KEY" in task_result["error"]


@patch("auditor.nodes.run_batch_node.get_worker_graph")
def test_run_batch_sequential_execution_runs_all_tasks(mock_get_worker_graph):
    mock_get_worker_graph.return_value = _stub_worker(
        [
            HumanMessage(content="task"),
            AIMessage(content="", tool_calls=[{"name": "t", "args": {}, "id": "1"}]),
            ToolMessage(content='{"signals": [], "errors": []}', tool_call_id="1"),
            AIMessage(content="done"),
        ]
    )

    state = _base_state(
        [
            {"sub_agent": "git_history", "task": "task-1"},
            {"sub_agent": "git_history", "task": "task-2"},
        ],
        execution="sequential",
    )
    result = run_batch_node(state)

    assert len(result["completed_batches"][0]) == 2
    assert mock_get_worker_graph.call_count == 2
