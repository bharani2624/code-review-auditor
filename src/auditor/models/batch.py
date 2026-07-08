from typing import Literal

from pydantic import BaseModel, Field

SubAgentId = Literal["static_analysis", "security_scan", "git_history"]


class TaskSpec(BaseModel):
    sub_agent: SubAgentId
    task: str


class OrchestratorOutput(BaseModel):
    done: bool = True
    tasks: list[TaskSpec] = Field(default_factory=list)
    execution: Literal["parallel", "sequential"] = "parallel"
    notes: list[str] = Field(default_factory=list)


class TaskResult(BaseModel):
    sub_agent: str
    task: str
    content: str
    tool_findings: list[dict] = Field(default_factory=list)
    error: str | None = None
