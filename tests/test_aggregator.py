from auditor.nodes.aggregator_node import aggregate_findings


def _finding(file, line, rule_id, source_tool, severity="warning", message="issue"):
    return {
        "file": file,
        "line": line,
        "column": 1,
        "rule_id": rule_id,
        "message": message,
        "severity": severity,
        "source_tool": source_tool,
        "raw": {"rule_id": rule_id},
    }


def test_merges_same_file_line_across_tools():
    static = [_finding("app.py", 3, "F401", "ruff", message="unused import")]
    security = [_finding("app.py", 3, "sec-rule", "semgrep", severity="error", message="dangerous call")]

    result = aggregate_findings(static, security, [])

    assert len(result) == 1
    merged = result[0]
    assert merged.source_tools == ["ruff", "semgrep"]
    assert merged.severity == "error"  # highest of warning/error
    assert merged.category == "security"  # semgrep present
    assert "unused import" in merged.message and "dangerous call" in merged.message
    assert merged.raw_by_tool.keys() == {"ruff", "semgrep"}
    assert merged.id == "app.py:3:F401-sec-rule"


def test_distinct_lines_stay_separate():
    static = [
        _finding("app.py", 3, "F401", "ruff"),
        _finding("app.py", 10, "F841", "ruff"),
    ]

    result = aggregate_findings(static, [], [])

    assert len(result) == 2
    lines = {f.line for f in result}
    assert lines == {3, 10}


def test_category_style_for_lint_only_finding():
    static = [_finding("app.js", 1, "no-unused-vars", "eslint")]
    result = aggregate_findings(static, [], [])
    assert result[0].category == "style"


def test_confidence_boosted_by_recurring_fix_history():
    static = [_finding("app.py", 3, "F401", "ruff")]
    signals = [
        {
            "file": "app.py",
            "line_ranges": [[3, 3]],
            "touch_count": 3,
            "fix_commit_count": 2,
            "risk_note": "recurring fix history",
            "raw_commit_subjects": ["fix: a", "fix: b"],
        }
    ]

    without_boost = aggregate_findings(static, [], [])[0].confidence
    with_boost = aggregate_findings(static, [], signals)[0].confidence

    assert with_boost > without_boost
    assert with_boost <= 1.0


def test_confidence_capped_at_one():
    static = [_finding("app.py", 3, "F401", "ruff")]
    security = [_finding("app.py", 3, "sec-rule", "semgrep")]
    signals = [
        {
            "file": "app.py",
            "line_ranges": [[3, 3]],
            "touch_count": 6,
            "fix_commit_count": 3,
            "risk_note": "recurring fix history",
            "raw_commit_subjects": [],
        }
    ]

    result = aggregate_findings(static, security, signals)
    assert result[0].confidence == 1.0


def test_no_findings_returns_empty_list():
    assert aggregate_findings([], [], []) == []
