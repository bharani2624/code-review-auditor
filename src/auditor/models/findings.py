from typing import Literal

from pydantic import BaseModel, Field


class Finding(BaseModel):
    file: str
    line: int
    column: int
    rule_id: str | None = None
    message: str
    severity: Literal["error", "warning", "info"] = "warning"
    source_tool: Literal["ruff", "eslint", "semgrep"]
    raw: dict = Field(default_factory=dict)


class ToolRunResult(BaseModel):
    ok: bool
    findings: list[Finding] = Field(default_factory=list)
    skipped_reason: str | None = None
    raw_stdout: str = ""
    exit_code: int | None = None


class AggregatedFinding(BaseModel):
    """Cross-tool, deduped finding produced by the aggregator.

    Deliberately not named `Finding` - that name is already the per-tool raw
    finding shape (singular source_tool, single raw dict). This is a distinct
    shape: one entry per (file, line), potentially merging multiple tools'
    findings for that location, with a stable `id` Phase 5's fix-suggestion
    agent references.
    """

    id: str
    file: str
    line: int
    severity: Literal["error", "warning", "info"] = "warning"
    message: str
    source_tools: list[str] = Field(default_factory=list)
    confidence: float = 0.5
    category: Literal["style", "security", "other"] = "other"
    raw_by_tool: dict[str, dict] = Field(default_factory=dict)


class FixSuggestion(BaseModel):
    """A suggested fix for one AggregatedFinding, produced by Phase 5's
    fix-suggestion agent. Never influences whether a finding exists - only
    how to fix an already-confirmed one.

    Two sources, never blended silently: "tool_autofix" is a deterministic
    patch straight from the tool (no LLM); "llm_suggested" is a single scoped
    Gemini call. "none" means neither was available - the finding still shows
    up in the report, just unfixed.
    """

    finding_id: str
    suggestion_source: Literal["tool_autofix", "llm_suggested", "none"]
    diff_text: str | None = None
    confidence: float | None = None
    reason: str | None = None
