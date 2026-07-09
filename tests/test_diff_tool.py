import subprocess

from auditor.tools.diff_tool import get_current_branch, get_diff


def test_get_current_branch_returns_checked_out_branch(tmp_git_repo):
    assert get_current_branch(tmp_git_repo) == "feature"


def test_get_current_branch_returns_none_for_detached_head(tmp_git_repo):
    subprocess.run(
        ["git", "checkout", "--detach", "HEAD"],
        cwd=tmp_git_repo, check=True, capture_output=True,
    )
    assert get_current_branch(tmp_git_repo) is None


def test_get_current_branch_returns_none_for_non_git_dir(tmp_path):
    assert get_current_branch(str(tmp_path)) is None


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
