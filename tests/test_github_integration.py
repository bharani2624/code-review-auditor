from unittest.mock import MagicMock, patch

import pytest

from auditor.github_integration import resolve_pr_refs


def test_resolve_pr_refs_requires_github_repo():
    with pytest.raises(ValueError, match="--github-repo"):
        resolve_pr_refs(None, 42)


@patch("auditor.github_integration.Github")
def test_resolve_pr_refs_returns_base_and_head_sha(mock_github_cls):
    mock_pull = MagicMock()
    mock_pull.base.sha = "abc123"
    mock_pull.head.sha = "def456"
    mock_repo = MagicMock()
    mock_repo.get_pull.return_value = mock_pull
    mock_github_cls.return_value.get_repo.return_value = mock_repo

    base, head = resolve_pr_refs("owner/repo", 42)

    assert base == "abc123"
    assert head == "def456"
    mock_repo.get_pull.assert_called_once_with(42)
    mock_github_cls.return_value.get_repo.assert_called_once_with("owner/repo")


@patch("auditor.github_integration.settings")
@patch("auditor.github_integration.Github")
def test_resolve_pr_refs_uses_token_when_configured(mock_github_cls, mock_settings):
    mock_settings.github_token = "ghp_faketoken"
    mock_pull = MagicMock()
    mock_pull.base.sha = "abc"
    mock_pull.head.sha = "def"
    mock_github_cls.return_value.get_repo.return_value.get_pull.return_value = mock_pull

    resolve_pr_refs("owner/repo", 1)

    mock_github_cls.assert_called_once_with("ghp_faketoken")
