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
