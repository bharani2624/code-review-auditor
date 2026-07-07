from auditor.tools.diff_tool import get_diff


def test_get_diff_detects_changed_python_file(tmp_git_repo):
    diff = get_diff(tmp_git_repo, "main", "feature")

    assert diff.base_ref == "main"
    assert diff.head_ref == "feature"
    assert len(diff.changed_files) == 1

    changed = diff.changed_files[0]
    assert changed.path == "app.py"
    assert changed.change_type == "modified"
    assert changed.language == "python"
    assert changed.added_lines == [1, 2, 3]
    assert changed.removed_lines == []
    assert changed.is_binary is False
