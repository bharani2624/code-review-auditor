import json
import re
import subprocess

from langchain_core.tools import tool

from auditor.logging_utils import get_logger
from auditor.models.history import GitHistorySignal
from config.settings import settings

logger = get_logger("auditor.tools.git_history")

_FIX_RE = re.compile(r"\b(fix|bug|revert|hotfix)\b", re.I)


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


def build_git_history_tool(repo_path: str, timeout: int):
    """Bind repo_path/timeout at construction time and return a `@tool`-wrapped
    function for the git_history ReAct sub-agent."""

    @tool
    def git_history_tool(file_paths: list[str], line_ranges: dict[str, list[int]]) -> str:
        """Check commit history for the given file paths for recurring risk
        signals (frequent touches, recurring fix commits). `line_ranges` must be
        a mapping of file path to the list of added line numbers for that file,
        taken verbatim from the task instructions. Returns a JSON object with
        "signals" and "errors"."""
        return json.dumps(
            run_git_history(
                file_paths, line_ranges, repo_path, timeout, settings.git_history_max_commits
            )
        )

    return git_history_tool
