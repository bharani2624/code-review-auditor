import re
import subprocess
from typing import Literal

from auditor.models.diff import ChangedFile, DiffResult

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

_LANGUAGE_BY_EXT = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".md": "markdown",
}

_STATUS_MAP = {
    "A": "added",
    "M": "modified",
    "D": "deleted",
}


# Input:  path, e.g. "app.py"
# Output: language string, e.g. "python" (falls back to "other" for unrecognized extensions)
def _classify_language(path: str) -> str:
    for ext, lang in _LANGUAGE_BY_EXT.items():
        if path.endswith(ext):
            return lang
    return "other"


# Input:  args (git subcommand + flags, e.g. ["diff", "--name-status", "main", "feature"]),
#         repo_path (working directory to run the command in)
# Output: raw stdout of the git command as a string
def _run_git(args: list[str], repo_path: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo_path,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


# Input:  output — raw stdout of `git diff --name-status <base> <head>`
#
# Command used:
#   git diff --name-status main feature
#
# Example output (from examples/sample_bad_repo, main vs feature):
#   M	app.py
#
# (format is "<status_code>\t<path>", or "R100\t<old_path>\t<new_path>" for renames)
#
# Output: dict mapping path -> change_type, e.g. {"app.py": "modified"}
def _parse_name_status(output: str) -> dict[str, str]:
    statuses: dict[str, str] = {}
    for line in output.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status_code = parts[0]
        if status_code.startswith("R"):
            statuses[parts[2]] = "renamed"
        else:
            statuses[parts[1]] = _STATUS_MAP.get(status_code[0], "modified")
    return statuses


# Input:  diff_text — raw stdout of `git diff -U0 <base> <head>` (unified diff, 0 lines of context)
#
# Command used:
#   git diff -U0 main feature
#
# Example output (from examples/sample_bad_repo, main vs feature):
#   diff --git a/app.py b/app.py
#   index 4693ad3..ac3de63 100644
#   --- a/app.py
#   +++ b/app.py
#   @@ -0,0 +1,3 @@
#   +import os
#   +
#   +
#
# Output: dict mapping path -> {"added": [line numbers], "removed": [line numbers]},
#         e.g. {"app.py": {"added": [1, 2, 3], "removed": []}}
def _parse_line_hunks(diff_text: str) -> dict[str, dict[str, list[int]]]:
    lines_by_file: dict[str, dict[str, list[int]]] = {}
    current_file: str | None = None
    old_path: str | None = None
    added_cursor = 0
    removed_cursor = 0

    for line in diff_text.splitlines():
        if line.startswith("--- "):
            path = line[4:]
            old_path = None if path == "/dev/null" else path[2:] if path.startswith("a/") else path
            continue

        if line.startswith("+++ "):
            path = line[4:]
            new_path = None if path == "/dev/null" else path[2:] if path.startswith("b/") else path
            current_file = new_path or old_path
            if current_file:
                lines_by_file.setdefault(current_file, {"added": [], "removed": []})
            continue

        if line.startswith("@@ "):
            match = _HUNK_RE.match(line)
            if match:
                removed_cursor = int(match.group(1))
                added_cursor = int(match.group(3))
            continue

        if current_file is None:
            continue

        if line.startswith("+") and not line.startswith("+++"):
            lines_by_file[current_file]["added"].append(added_cursor)
            added_cursor += 1
        elif line.startswith("-") and not line.startswith("---"):
            lines_by_file[current_file]["removed"].append(removed_cursor)
            removed_cursor += 1

    return lines_by_file


# Input:  repo_path (local git repo to diff), base_ref/head_ref (two git refs to compare,
#         e.g. "main" and "feature" — branches, tags, or commit SHAs)
# Output: DiffResult — typed, validated summary of every changed file between the two refs,
#         including per-file language classification and exact added/removed line numbers
#
# Example call (from our Day 1 verification run):
#   get_diff("examples/sample_bad_repo", "main", "feature")
# ->
#   DiffResult(
#       repo_path="examples/sample_bad_repo", base_ref="main", head_ref="feature",
#       changed_files=[
#           ChangedFile(path="app.py", change_type="modified", language="python",
#                       added_lines=[1, 2, 3], removed_lines=[], is_binary=False),
#       ],
#   )
def get_diff(repo_path: str, base_ref: str, head_ref: str) -> DiffResult:
    # command used here to get the changed file list + change type per file (see _parse_name_status)
    name_status_output = _run_git(["diff", "--name-status", base_ref, head_ref], repo_path)
    statuses = _parse_name_status(name_status_output)

    # command used here to get the unified diff output, for exact line-number extraction (see _parse_line_hunks)
    unified_diff_output = _run_git(["diff", "-U0", base_ref, head_ref], repo_path)
    line_hunks = _parse_line_hunks(unified_diff_output)

    changed_files = []
    for path, change_type in statuses.items():
        hunks = line_hunks.get(path, {"added": [], "removed": []})
        changed_files.append(
            ChangedFile(
                path=path,
                change_type=change_type,  # type: ignore[arg-type]
                language=_classify_language(path),  # type: ignore[arg-type]
                added_lines=hunks["added"],
                removed_lines=hunks["removed"],
                is_binary=path not in line_hunks,
            )
        )

    return DiffResult(
        repo_path=repo_path,
        base_ref=base_ref,
        head_ref=head_ref,
        changed_files=changed_files,
    )


# Input:  repo_path="examples/sample_bad_repo" (currently checked out on branch "feature")
#
# Command used: git rev-parse --abbrev-ref HEAD
#
# Output: "feature", or None if the repo is in a detached-HEAD state (result
#         would literally be the string "HEAD") or the command fails (not a
#         git repo, git missing, etc.) - lets the CLI fall back to requiring
#         an explicit --head rather than reviewing an ambiguous ref.
def get_current_branch(repo_path: str) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=repo_path,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return None
    if proc.returncode != 0:
        return None
    branch = proc.stdout.strip()
    return branch if branch and branch != "HEAD" else None
