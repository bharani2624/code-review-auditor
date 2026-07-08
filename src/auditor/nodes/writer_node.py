import json

from langchain_core.messages import HumanMessage, SystemMessage

from auditor.llm import get_llm
from auditor.llm_utils import invoke_structured_with_retry
from auditor.logging_utils import get_logger
from auditor.models.findings import AggregatedFinding, FixSuggestion
from auditor.models.report import FindingExplanation, WriterOutput
from auditor.prompts.loader import load_node_prompt
from auditor.state import AuditState

logger = get_logger("auditor.nodes.writer")

_SEVERITY_RANK = {"error": 2, "warning": 1, "info": 0}

_FIX_SOURCE_LABEL = {
    "tool_autofix": "✓ deterministic fix",
    "llm_suggested": "🤖 AI-suggested, review before applying",
    "none": "no suggested fix",
}


# Deterministic fallback used when the Gemini call fails - mirrors the
# graceful-degradation pattern already used by orchestrator_node/llm_fix_tool.
#
# Input:  [AggregatedFinding(id="a", severity="error"), AggregatedFinding(id="b", severity="warning")]
# Output: WriterOutput(
#           summary="2 finding(s) across 2 file(s). Worst severity: error.",
#           explanations=[FindingExplanation(finding_id="a", explanation="unused import"), ...],
#         )
def _rule_based_writer_output(findings: list[AggregatedFinding]) -> WriterOutput:
    if not findings:
        return WriterOutput(summary="No findings.", explanations=[])

    files = {f.file for f in findings}
    worst = max((f.severity for f in findings), key=lambda s: _SEVERITY_RANK[s])
    summary = f"{len(findings)} finding(s) across {len(files)} file(s). Worst severity: {worst}."
    return WriterOutput(
        summary=summary,
        explanations=[
            FindingExplanation(finding_id=f.id, explanation=f.message) for f in findings
        ],
    )


# Input:  findings=[AggregatedFinding(id="app.py:1:F401", message="unused import", ...)]
#
# Step:
#   1. Ask Gemini (.with_structured_output(WriterOutput)) for a short
#      explanation per finding_id + one summary paragraph - see prompts/nodes/writer.xml
#   2. On any LLM failure (after 1 retry), fall back to _rule_based_writer_output
#      (explanation = the finding's own tool message, summary = a templated sentence)
#   3. Contract enforcement: even on the LLM path, if a finding's id got no
#      explanation, patch in its own message as a fallback (never leave a
#      finding without narration in the final report)
#
# Output: WriterOutput(summary=..., explanations=[...])  - always covers every
#         finding_id in `findings`, never omits one.
def _get_writer_output(findings: list[AggregatedFinding]) -> WriterOutput:
    if not findings:
        return WriterOutput(summary="No findings.", explanations=[])

    try:
        prompt_text = load_node_prompt("writer").replace(
            "__FINDINGS_JSON__", json.dumps([f.model_dump() for f in findings])
        )
        structured_llm = get_llm(temperature=0.0).with_structured_output(WriterOutput)
        output: WriterOutput = invoke_structured_with_retry(
            structured_llm,
            [
                SystemMessage(content=prompt_text),
                HumanMessage(content="Write the explanations and summary for these findings."),
            ],
        )
    except Exception as e:
        logger.error("writer LLM call failed after retry, falling back to templated text: %s", e)
        return _rule_based_writer_output(findings)

    # Contract enforcement: patch in a fallback explanation for any finding_id
    # the LLM's response omitted, mirroring orchestrator_node's omitted-file safety net.
    explained_ids = {e.finding_id for e in output.explanations}
    for f in findings:
        if f.id not in explained_ids:
            logger.warning("writer omitted explanation for %s; injecting fallback", f.id)
            output = output.model_copy(
                update={
                    "explanations": output.explanations
                    + [FindingExplanation(finding_id=f.id, explanation=f.message)]
                }
            )
    return output


# Input:  finding=AggregatedFinding(id="app.py:1:F401", file="app.py", line=1, ...),
#         suggestion=FixSuggestion(suggestion_source="tool_autofix", diff_text="--- ...") or None
#
# Output: a markdown fragment like:
#   **Suggested Fix:** ✓ deterministic fix
#   ```diff
#   --- app.py
#   +++ app.py
#   ...
#   ```
# or, if suggestion is None/"none":
#   **Suggested Fix:** no suggested fix (no tool autofix available and LLM call failed: ...)
def _render_suggested_fix(suggestion: FixSuggestion | None) -> str:
    if suggestion is None:
        return f"**Suggested Fix:** {_FIX_SOURCE_LABEL['none']}"

    label = _FIX_SOURCE_LABEL[suggestion.suggestion_source]
    if suggestion.diff_text:
        return f"**Suggested Fix:** {label}\n```diff\n{suggestion.diff_text}\n```"
    if suggestion.reason:
        return f"**Suggested Fix:** {label} ({suggestion.reason})"
    return f"**Suggested Fix:** {label}"


# Input:  finding=AggregatedFinding(...), explanation="...", suggestion=FixSuggestion|None
#
# Output: one markdown section:
#   ### app.py:1 — `os` imported but unused (warning, confidence 0.5)
#   | Field | Value |
#   | --- | --- |
#   | Source tool(s) | ruff |
#   | Category | style |
#
#   <explanation text>
#
#   **Suggested Fix:** ...
def _render_finding_section(
    finding: AggregatedFinding, explanation: str, suggestion: FixSuggestion | None
) -> str:
    header = f"### {finding.file}:{finding.line} — {finding.message} ({finding.severity}, confidence {finding.confidence})"
    metadata_table = (
        "| Field | Value |\n"
        "| --- | --- |\n"
        f"| Source tool(s) | {', '.join(finding.source_tools)} |\n"
        f"| Category | {finding.category} |"
    )
    return "\n\n".join([header, metadata_table, explanation, _render_suggested_fix(suggestion)])


# Input state:
#   aggregated_findings = [AggregatedFinding.model_dump(), ...]  (from aggregator_node)
#   fix_suggestions     = [FixSuggestion.model_dump(), ...]      (from fix_suggestion_agent, may be [])
#
# Step:
#   1. Get per-finding explanations + a summary paragraph (LLM, with a rule-based fallback)
#   2. Deterministically build one markdown section per finding - table
#      structure and ordering are never LLM-controlled, only the prose is
#   3. Sort findings worst-severity-first so the most important issues surface at the top
#
# Output state update:
#   {"report_markdown": "# Code Review Report\n\n<summary>\n\n---\n\n### ...\n\n### ...\n"}
def writer_node(state: AuditState) -> dict:
    findings = [AggregatedFinding(**f) for f in state.get("aggregated_findings", [])]
    suggestions_by_id = {
        s["finding_id"]: FixSuggestion(**s) for s in state.get("fix_suggestions", [])
    }

    writer_output = _get_writer_output(findings)
    explanations_by_id = {e.finding_id: e.explanation for e in writer_output.explanations}

    sorted_findings = sorted(
        findings, key=lambda f: _SEVERITY_RANK[f.severity], reverse=True
    )
    sections = [
        _render_finding_section(
            f, explanations_by_id.get(f.id, f.message), suggestions_by_id.get(f.id)
        )
        for f in sorted_findings
    ]

    report = "\n\n".join(
        ["# Code Review Report", writer_output.summary, "---", *sections]
        if sections
        else ["# Code Review Report", writer_output.summary]
    )

    logger.info("writer produced a report covering %d finding(s)", len(findings))
    return {"report_markdown": report}
