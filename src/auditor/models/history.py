from pydantic import BaseModel, Field


class GitHistorySignal(BaseModel):
    """A contextual risk signal derived from a file's commit history.

    Deliberately not folded into `Finding` - it has no line/column/severity of
    its own. It's a signal the aggregator uses to boost confidence on findings
    that already exist, not a finding in its own right.
    """

    file: str
    line_ranges: list[list[int]] = Field(default_factory=list)
    touch_count: int = 0
    fix_commit_count: int = 0
    risk_note: str = ""
    raw_commit_subjects: list[str] = Field(default_factory=list)
