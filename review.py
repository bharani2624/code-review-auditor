import json
import uuid

import typer

from auditor.github_integration import resolve_pr_refs
from auditor.graph import build_graph
from auditor.logging_utils import get_logger, get_run_log_path
from auditor.tools.diff_tool import get_diff

app = typer.Typer()
logger = get_logger("auditor.cli")


@app.command()
def main(
    repo: str = typer.Option(..., help="Path to the local git repo to review"),
    base: str = typer.Option(None, help="Base git ref (ignored if --pr is given)"),
    head: str = typer.Option(None, help="Head git ref (required unless --pr is given)"),
    pr: int = typer.Option(None, help="GitHub PR number - resolves base/head via the GitHub API instead of --base/--head"),
    github_repo: str = typer.Option(
        None, "--github-repo", help="owner/repo slug, required when using --pr"
    ),
    as_json: bool = typer.Option(
        False, "--json", help="Print the raw findings/suggestions JSON instead of the markdown report"
    ),
):
    if pr is not None:
        base, head = resolve_pr_refs(github_repo, pr)
        logger.info("resolved PR #%d on %s -> base=%s head=%s", pr, github_repo, base, head)
    elif not head:
        raise typer.BadParameter("either --head or --pr is required")
    else:
        base = base or "main"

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
        print(
            json.dumps(
                {
                    "aggregated_findings": result.get("aggregated_findings", []),
                    "fix_suggestions": result.get("fix_suggestions", []),
                    "git_history_signals": result.get("git_history_signals", []),
                },
                indent=2,
            )
        )
    else:
        print(result.get("report_markdown", ""))
    logger.info("run log written to %s", get_run_log_path())


if __name__ == "__main__":
    app()
