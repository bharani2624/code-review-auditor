from pydantic import BaseModel, Field


class FileAgentPlan(BaseModel):
    file: str
    run_static_analysis: bool
    run_security_scan: bool
    run_git_history: bool
    reason: str = ""


class PlannerOutput(BaseModel):
    file_plans: list[FileAgentPlan] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
