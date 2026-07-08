from pydantic import BaseModel, Field


class FindingExplanation(BaseModel):
    """One human-readable explanation the writer's LLM call produces for a
    specific AggregatedFinding.id. Never used to decide whether a finding
    exists or to alter its data - purely narrative text layered on top of an
    already-confirmed, already-typed finding."""

    finding_id: str
    explanation: str


class WriterOutput(BaseModel):
    """What we let the writer's LLM call produce: a short explanation per
    finding plus one summary paragraph. The markdown table itself (file,
    line, severity, confidence, source tools, suggested fix) is built by
    deterministic Python - never by the model - so structure can't drift or
    hallucinate rows."""

    summary: str
    explanations: list[FindingExplanation] = Field(default_factory=list)
