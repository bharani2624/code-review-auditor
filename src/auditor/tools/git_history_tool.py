import json
import re
import subprocess

from langchain_core.tools import tool

from auditor.context import get_repo_path, get_tool_timeout
from auditor.logging_utils import get_logger
from auditor.models.history import GitHistorySignal
from auditor.settings import settings

logger = get_logger("auditor.tools.git_history")

# Commit subjects matching any of these words count as "fix" commits
_FIX_RE = re.compile(r"\b(fix|bug|revert|hotfix)\b", re.I)


# Input:  [12, 13, 14, 20, 21]
# Output: [(12, 14), (20, 21)]   — contiguous runs collapsed into (start, end) pairs
#
# Why: git log -L wants a start,end span, not a scattered list of line numbers.
def _group_contiguous(lines: list[int]) -> list[tuple[int, int]]:
    if not lines:
        return []
    ordered = sorted(set(lines))
    ranges: list[tuple[int, int]] = []
    start = prev = ordered[0]
    for n in ordered[1:]:
        if n == prev + 1:
            prev = n
            continue
        ranges.append((start, prev))
        start = prev = n
    ranges.append((start, prev))
    return ranges


# Input:  args=["--follow", "-s", "--max-count=10", "--pretty=format:%s", "--", "app.py"],
#         repo_path="/Users/abd/my-app", timeout=30
#
# Command used:
#   git log --follow -s --max-count=10 --pretty=format:%s -- app.py
#   (cwd = repo_path)
#
# Example stdout:
#   fix: handle null user
#   refactor auth helper
#   hotfix: race on login
#
# Output: ["fix: handle null user", "refactor auth helper", "hotfix: race on login"]
#         or None if git exited non-zero
def _run_git_log(args: list[str], repo_path: str, timeout: int) -> list[str] | None:
    proc = subprocess.run(
        ["git", "log", *args],
        cwd=repo_path,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if proc.returncode != 0:
        return None
    return [line for line in proc.stdout.splitlines() if line.strip()]


# Input:  file_path="app.py", ranges=[(12, 14)], repo_path=..., timeout=30, max_commits=10
#
# Commands used (prefer line-range history, fall back to whole-file):
#   Per range:
#     git log -L 12,14:app.py -s --max-count=10 --pretty=format:%s
#   If -L fails (rename/binary/old git), fall back:
#     git log --follow -s --max-count=10 --pretty=format:%s -- app.py
#
# Output: list of commit subjects (may have duplicates across overlapping ranges)
def _collect_subjects(
    file_path: str, ranges: list[tuple[int, int]], repo_path: str, timeout: int, max_commits: int
) -> list[str]:
    whole_file_args = [
        "--follow", "-s", f"--max-count={max_commits}", "--pretty=format:%s", "--", file_path,
    ]
    if not ranges:
        return _run_git_log(whole_file_args, repo_path, timeout) or []

    subjects: list[str] = []
    for start, end in ranges:
        line_args = [
            "-L", f"{start},{end}:{file_path}", "-s",
            f"--max-count={max_commits}", "--pretty=format:%s",
        ]
        result = _run_git_log(line_args, repo_path, timeout)
        if result is None:
            # -L can fail on some git versions/edge cases (renamed/binary files); fall
            # back to whole-file history for this range rather than dropping it.
            result = _run_git_log(whole_file_args, repo_path, timeout) or []
        subjects.extend(result)
    return subjects


# Input:  file_paths=["app.py"],
#         line_ranges={"app.py": [12, 13, 14]},
#         repo_path="/Users/abd/my-app", timeout=30
#
# Risk rules after collecting subjects:
#   fix_commit_count >= 2  → risk_note = "recurring fix history"
#   touch_count >= 5       → risk_note = "frequently modified"
#   else                   → risk_note = ""
#
# Output: {
#   "signals": [{
#     "file": "app.py",
#     "line_ranges": [[12, 14]],
#     "touch_count": 3,
#     "fix_commit_count": 2,
#     "risk_note": "recurring fix history",
#     "raw_commit_subjects": ["fix: ...", "hotfix: ...", "refactor ..."],
#   }],
#   "errors": [],
# }
def run_git_history(
    file_paths: list[str],
    line_ranges: dict[str, list[int]],
    repo_path: str,
    timeout: int,
    max_commits: int = 10,
) -> dict:
    if not file_paths:
        return {"signals": [], "errors": []}

    logger.info("running git history on %d file(s): %s", len(file_paths), file_paths)

    signals = []
    errors = []
    for file_path in file_paths:
        ranges = _group_contiguous(line_ranges.get(file_path, []))
        try:
            subjects = _collect_subjects(file_path, ranges, repo_path, timeout, max_commits)
        except FileNotFoundError:
            logger.error("git not installed; skipping git history")
            errors.append("git not installed")
            break
        except subprocess.TimeoutExpired:
            logger.error("git log timed out for %s after %ds", file_path, timeout)
            errors.append(f"{file_path}: timeout")
            continue

        touch_count = len(subjects)
        fix_commit_count = sum(1 for s in subjects if _FIX_RE.search(s))
        if fix_commit_count >= 2:
            risk_note = "recurring fix history"
        elif touch_count >= 5:
            risk_note = "frequently modified"
        else:
            risk_note = ""

        signals.append(
            GitHistorySignal(
                file=file_path,
                line_ranges=[list(r) for r in ranges],
                touch_count=touch_count,
                fix_commit_count=fix_commit_count,
                risk_note=risk_note,
                raw_commit_subjects=subjects,
            ).model_dump()
        )

    logger.info("git history produced %d signal(s), %d error(s)", len(signals), len(errors))
    return {"signals": signals, "errors": errors}


# Input:  file_paths=["app.py"], line_ranges={"app.py": [1,2,3]}  (the only
#         arguments the LLM supplies - it must pass line_ranges through
#         verbatim from its task text, per prompts/workers/git_history.xml)
# repo_path/timeout read from context - see static_analysis_tool.py's comment.
@tool
def git_history_tool(file_paths: list[str], line_ranges: dict[str, list[int]]) -> str:
    """Check commit history for the given file paths for recurring risk
    signals (frequent touches, recurring fix commits). `line_ranges` must be
    a mapping of file path to the list of added line numbers for that file,
    taken verbatim from the task instructions. Returns a JSON object with
    "signals" and "errors"."""
    return json.dumps(
        run_git_history(
            file_paths,
            line_ranges,
            get_repo_path(),
            get_tool_timeout(),
            settings.git_history_max_commits,
        )
    )
