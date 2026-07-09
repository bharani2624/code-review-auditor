import json
import uuid

import typer

from auditor.github_integration import resolve_pr_refs
from auditor.graph import build_graph
from auditor.logging_utils import get_logger, get_run_log_path
from auditor.tools.diff_tool import get_current_branch, get_diff

app = typer.Typer()
logger = get_logger("auditor.cli")


@app.command()
def main(
    repo: str = typer.Option(".", help="Path to the local git repo to review (defaults to the current directory)"),
    base: str = typer.Option(None, help="Base git ref (ignored if --pr is given; defaults to 'main')"),
    head: str = typer.Option(
        None, help="Head git ref (defaults to the currently checked-out branch; required if that can't be detected and --pr isn't given)"
    ),
    pr: int = typer.Option(None, help="GitHub PR number - resolves base/head via the GitHub API instead of --base/--head"),
    github_repo: str = typer.Option(
        None, "--github-repo", help="owner/repo slug, required when using --pr"
    ),
    as_json: bool = typer.Option(
        False, "--json", help="Print the raw findings/suggestions JSON instead of the markdown report"
    ),
    output: str = typer.Option(
        None, "--output", "-o", help="Write the report to this file (in addition to printing it)"
    ),
):
    if pr is not None:
        base, head = resolve_pr_refs(github_repo, pr)
        logger.info("resolved PR #%d on %s -> base=%s head=%s", pr, github_repo, base, head)
    else:
        base = base or "main"
        if not head:
            head = get_current_branch(repo)
            if not head:
                raise typer.BadParameter(
                    "--head is required (couldn't auto-detect the current branch - "
                    "you may be in a detached HEAD state or --repo isn't a git repo)"
                )
            logger.info("no --head given; using current branch %r", head)

    diff = get_diff(repo, base, head)
    logger.info("diff detected: %d changed file(s)", len(diff.changed_files))

    graph = build_graph()
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = graph.invoke(
        {
            "repo_path": repo,
            "base_ref": base,
            "head_ref": head,
            "diff_result": diff.model_dump(),
        },
        config=config,
    )

    if as_json:
        rendered = json.dumps(
            {
                "aggregated_findings": result.get("aggregated_findings", []),
                "fix_suggestions": result.get("fix_suggestions", []),
                "git_history_signals": result.get("git_history_signals", []),
            },
            indent=2,
        )
    else:
        rendered = result.get("report_markdown", "")

    print(rendered)
    if output:
        with open(output, "w") as f:
            f.write(rendered)
        logger.info("report written to %s", output)
    logger.info("run log written to %s", get_run_log_path())
