from auditor.nodes.synthesizer_node import synthesizer_node


def test_synthesizer_routes_findings_by_sub_agent():
    state = {
        "completed_batches": [
            [
                {
                    "sub_agent": "static_analysis",
                    "task": "t1",
                    "content": "found stuff",
                    "tool_findings": [{"file": "app.py", "rule_id": "F401"}],
                    "error": None,
                },
                {
                    "sub_agent": "security_scan",
                    "task": "t2",
                    "content": "clean",
                    "tool_findings": [],
                    "error": "semgrep not installed",
                },
                {
                    "sub_agent": "git_history",
                    "task": "t3",
                    "content": "history checked",
                    "tool_findings": [{"file": "app.py", "touch_count": 4}],
                    "error": None,
                },
            ]
        ]
    }

    result = synthesizer_node(state)

    assert result["static_findings"] == [{"file": "app.py", "rule_id": "F401"}]
    assert result["security_findings"] == []
    assert result["security_scan_errors"] == ["semgrep not installed"]
    assert result["git_history_signals"] == [{"file": "app.py", "touch_count": 4}]
    assert result["static_analysis_errors"] == []
    assert result["git_history_errors"] == []


def test_synthesizer_handles_no_batches():
    result = synthesizer_node({})
    assert result == {
        "static_findings": [],
        "static_analysis_errors": [],
        "security_findings": [],
        "security_scan_errors": [],
        "git_history_signals": [],
        "git_history_errors": [],
    }
