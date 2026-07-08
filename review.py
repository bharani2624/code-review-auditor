import json
import uuid

import typer

from auditor.graph import build_graph
from auditor.logging_utils import get_logger, get_run_log_path
from auditor.tools.diff_tool import get_diff

app = typer.Typer()
logger = get_logger("auditor.cli")


@app.command()
def main(
    repo: str = typer.Option(..., help="Path to the local git repo to review"),
    base: str = typer.Option("main", help="Base git ref"),
    head: str = typer.Option(..., help="Head git ref"),
):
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
    logger.info("run log written to %s", get_run_log_path())


if __name__ == "__main__":
    app()
