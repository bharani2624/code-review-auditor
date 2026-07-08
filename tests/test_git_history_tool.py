from auditor.tools.git_history_tool import _group_contiguous, run_git_history


def test_group_contiguous():
    assert _group_contiguous([]) == []
    assert _group_contiguous([1, 2, 3]) == [(1, 3)]
    assert _group_contiguous([1, 2, 5, 6, 7, 10]) == [(1, 2), (5, 7), (10, 10)]


def test_run_git_history_detects_recurring_fix(tmp_git_repo_with_history):
    result = run_git_history(
        ["app.py"], {"app.py": [2]}, tmp_git_repo_with_history, timeout=15, max_commits=10
    )

    assert result["errors"] == []
    assert len(result["signals"]) == 1
    signal = result["signals"][0]
    assert signal["file"] == "app.py"
    assert signal["touch_count"] >= 3
    assert signal["fix_commit_count"] == 2
    assert signal["risk_note"] == "recurring fix history"
    assert len(signal["raw_commit_subjects"]) == signal["touch_count"]


def test_run_git_history_no_files_returns_empty(tmp_git_repo_with_history):
    result = run_git_history([], {}, tmp_git_repo_with_history, timeout=15)
    assert result == {"signals": [], "errors": []}


def test_run_git_history_per_file_resilience(tmp_git_repo_with_history):
    result = run_git_history(
        ["app.py", "does_not_exist.py"],
        {"app.py": [2], "does_not_exist.py": [1]},
        tmp_git_repo_with_history,
        timeout=15,
    )

    assert result["errors"] == []
    signals_by_file = {s["file"]: s for s in result["signals"]}
    assert signals_by_file["app.py"]["touch_count"] >= 3
    # a file with no resolvable git history simply reports zero touches, not a crash
    assert signals_by_file["does_not_exist.py"]["touch_count"] == 0
