"""Structural checks for .github/workflows/review.yml.

This can't substitute for a real GitHub Actions run (no repo remote / no `gh`
CLI were available in the environment this was built in - see the plan doc's
Phase 8 section), but it catches YAML syntax errors and missing/renamed keys
that would otherwise only surface after actually pushing to GitHub.
"""

from pathlib import Path

import yaml

_WORKFLOW_PATH = Path(__file__).parent.parent / ".github" / "workflows" / "review.yml"


def _load_workflow() -> dict:
    with open(_WORKFLOW_PATH) as f:
        return yaml.safe_load(f)


def test_workflow_file_is_valid_yaml():
    workflow = _load_workflow()
    assert workflow["name"] == "Code Review"


def test_workflow_triggers_on_pull_request_events():
    workflow = _load_workflow()
    # PyYAML (YAML 1.1) parses a bare `on:` key as the boolean True - the
    # workflow file quotes it ("on":) specifically so this loads as the
    # string key "on", not True. If this assertion ever fails with a KeyError
    # on "on", check that the workflow file didn't lose its quotes.
    pull_request_trigger = workflow["on"]["pull_request"]
    assert set(pull_request_trigger["types"]) == {"opened", "synchronize", "reopened"}


def test_workflow_has_pull_requests_write_permission():
    # required for the `gh pr comment` step to be able to post
    workflow = _load_workflow()
    assert workflow["permissions"]["pull-requests"] == "write"


def test_workflow_checks_out_full_history():
    workflow = _load_workflow()
    steps = workflow["jobs"]["review"]["steps"]
    checkout_step = next(s for s in steps if s.get("uses", "").startswith("actions/checkout"))
    assert checkout_step["with"]["fetch-depth"] == 0


def test_workflow_uses_pr_event_shas_not_branch_names():
    workflow = _load_workflow()
    steps = workflow["jobs"]["review"]["steps"]
    review_step = next(s for s in steps if s.get("name") == "Run code review")
    assert "github.event.pull_request.base.sha" in review_step["run"]
    assert "github.event.pull_request.head.sha" in review_step["run"]


def test_workflow_posts_a_pr_comment_using_github_token():
    workflow = _load_workflow()
    steps = workflow["jobs"]["review"]["steps"]
    comment_step = next(s for s in steps if s.get("name") == "Post review as a PR comment")
    assert "secrets.GITHUB_TOKEN" in comment_step["env"]["GH_TOKEN"]
    assert "gh pr comment" in comment_step["run"]


def test_workflow_supports_both_llm_providers():
    workflow = _load_workflow()
    steps = workflow["jobs"]["review"]["steps"]
    review_step = next(s for s in steps if s.get("name") == "Run code review")
    env = review_step["env"]
    assert "GEMINI_API_KEY" in env
    assert "GROQ_API_KEY" in env
    assert "LLM_PROVIDER" in env
