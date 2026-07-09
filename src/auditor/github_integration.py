from github import Github

from auditor.settings import settings


# Input:  github_repo="owner/repo", pr_number=42
#
# Step: authenticate with settings.github_token if set (unauthenticated calls
#       work for public repos but hit GitHub's much lower rate limit), fetch
#       the PR, and return its base/head commit SHAs - NOT branch names, since
#       branch names can move or not exist locally; SHAs are exact and work
#       with the existing get_diff(repo, base, head) flow unchanged (git diff
#       accepts a SHA anywhere it accepts a ref).
#
# Output: ("abc1234...", "def5678...")  (base_sha, head_sha)
#
# Raises: ValueError if github_repo is missing; whatever PyGithub raises
#         (e.g. UnknownObjectException) if the repo/PR doesn't exist or the
#         token lacks access - the caller (review.py) lets this surface as a
#         clear CLI error rather than silently falling back, since a
#         misconfigured --pr invocation should fail loudly, not review the
#         wrong thing.
def resolve_pr_refs(github_repo: str | None, pr_number: int) -> tuple[str, str]:
    if not github_repo:
        raise ValueError("--github-repo is required when using --pr")

    gh = Github(settings.github_token) if settings.github_token else Github()
    repo_obj = gh.get_repo(github_repo)
    pull = repo_obj.get_pull(pr_number)
    return pull.base.sha, pull.head.sha
