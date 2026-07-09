"""Shared domain constants for the code-review auditor.

Grouped by pipeline stage. Import from here instead of duplicating magic
strings/numbers across nodes and tools.
"""

import re
from typing import Literal

# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

CODE_LANGUAGES: frozenset[str] = frozenset({"python", "javascript", "typescript"})

ALL_SUB_AGENTS: tuple[str, ...] = ("static_analysis", "security_scan", "git_history")

# ---------------------------------------------------------------------------
# Severity (aggregator, writer)
# ---------------------------------------------------------------------------

SEVERITY_RANK: dict[str, int] = {"error": 2, "warning": 1, "info": 0}

Severity = Literal["error", "warning", "info"]

# ---------------------------------------------------------------------------
# Aggregator
# ---------------------------------------------------------------------------

TOOL_BASE_CONFIDENCE: dict[str, float] = {"ruff": 0.5, "eslint": 0.5, "semgrep": 0.6}

STYLE_TOOLS: frozenset[str] = frozenset({"ruff", "eslint"})

SECURITY_TOOLS: frozenset[str] = frozenset({"semgrep"})

RISK_BOOST: dict[str, float] = {
    "recurring fix history": 0.3,
    "frequently modified": 0.15,
}

# ---------------------------------------------------------------------------
# Writer
# ---------------------------------------------------------------------------

FIX_SOURCE_LABEL: dict[str, str] = {
    "tool_autofix": "✓ deterministic fix",
    "llm_suggested": "🤖 AI-suggested, review before applying",
    "none": "no suggested fix",
}

# ---------------------------------------------------------------------------
# Run batch / synthesizer
# ---------------------------------------------------------------------------

# JSON key each sub-agent's tool uses for structured results in its payload.
FINDINGS_KEY: dict[str, str] = {
    "static_analysis": "findings",
    "security_scan": "findings",
    "git_history": "signals",
}

# sub_agent name → (findings state key, errors state key)
SYNTHESIZER_STATE_KEYS: dict[str, tuple[str, str]] = {
    "static_analysis": ("static_findings", "static_analysis_errors"),
    "security_scan": ("security_findings", "security_scan_errors"),
    "git_history": ("git_history_signals", "git_history_errors"),
}

# ---------------------------------------------------------------------------
# File extensions
# ---------------------------------------------------------------------------

JS_TS_EXTENSIONS: tuple[str, ...] = (".js", ".jsx", ".ts", ".tsx")

SCANNABLE_EXTENSIONS: tuple[str, ...] = (".py", ".js", ".jsx", ".ts", ".tsx")

# ---------------------------------------------------------------------------
# Diff tool
# ---------------------------------------------------------------------------

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

LANGUAGE_BY_EXT: dict[str, str] = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".md": "markdown",
}

GIT_STATUS_MAP: dict[str, str] = {
    "A": "added",
    "M": "modified",
    "D": "deleted",
}

# ---------------------------------------------------------------------------
# Semgrep
# ---------------------------------------------------------------------------

SEMGREP_SEVERITY_MAP: dict[str, str] = {
    "ERROR": "error",
    "WARNING": "warning",
    "INFO": "info",
}

# ---------------------------------------------------------------------------
# Git history
# ---------------------------------------------------------------------------

FIX_COMMIT_RE = re.compile(r"\b(fix|bug|revert|hotfix)\b", re.I)

# ---------------------------------------------------------------------------
# LLM fix suggestion
# ---------------------------------------------------------------------------

LLM_FIX_WINDOW_LINES: int = 10
