from typing import Literal

from pydantic import BaseModel, Field


class RuffFinding(BaseModel):
    file: str
    line: int
    column: int
    rule_code: str
    message: str
    severity: Literal["error", "warning", "info"] = "warning"
    source_tool: Literal["ruff"] = "ruff"
    raw: dict = Field(default_factory=dict)


class RuffRunResult(BaseModel):
    ok: bool
    findings: list[RuffFinding] = Field(default_factory=list)
    skipped_reason: str | None = None
    raw_stdout: str = ""
    exit_code: int | None = None
