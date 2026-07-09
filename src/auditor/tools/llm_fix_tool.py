import os

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from auditor.constants import LLM_FIX_WINDOW_LINES
from auditor.llm import get_llm
from auditor.llm_utils import invoke_structured_with_retry
from auditor.models.findings import AggregatedFinding, FixSuggestion
from auditor.prompts.loader import load_node_prompt


class _LlmFixOutput(BaseModel):
    """What we let the LLM actually produce - deliberately lean. finding_id and
    suggestion_source are always set by us afterward, never by the model, so
    it can't mislabel its own output or reference the wrong finding."""

    diff_text: str | None = None
    confidence: float | None = None
    reason: str | None = None


# Input:  file_path="app.py", repo_path="/Users/abd/my-app", line=10, window=10
#
# Step: read the whole file, then slice lines (line-1-window) .. (line+window),
#       prefixed with 1-based line numbers so the model can see exactly which
#       line is flagged without re-deriving offsets itself.
#
# Output (line=10, short file): a numbered text block like:
#   "1: import os\n2: import subprocess\n...\n10: subprocess.run(cmd, shell=True)\n..."
def _read_code_window(file_path: str, repo_path: str, line: int, window: int = LLM_FIX_WINDOW_LINES) -> str:
    full_path = os.path.join(repo_path, file_path)
    try:
        with open(full_path) as f:
            lines = f.readlines()
    except OSError:
        return ""

    start = max(0, line - 1 - window)
    end = min(len(lines), line + window)
    return "".join(f"{i + 1}: {lines[i]}" for i in range(start, end))


# Input:  finding=AggregatedFinding(id="app.py:10:...", file="app.py", line=10,
#                                    message="dangerous subprocess call", ...),
#         repo_path="/Users/abd/my-app"
#
# Step:
#   1. Read a small window of code around the flagged line (never the whole file)
#   2. Ask Gemini for a minimal, scoped fix via .with_structured_output(_LlmFixOutput)
#   3. Wrap the model's lean output into a full FixSuggestion, setting
#      finding_id/suggestion_source ourselves (never trusting the model for those)
#
# Output: FixSuggestion(finding_id="app.py:10:...", suggestion_source="llm_suggested",
#                        diff_text="...", ...)
#         or suggestion_source="none" if the model declined (diff_text=None)
#
# Raises: whatever invoke_structured_with_retry raises after its retry - the
#         caller (fix_suggestion_agent_node) is responsible for catching this
#         and degrading to suggestion_source="none".
def suggest_fix_llm(finding: AggregatedFinding, repo_path: str) -> FixSuggestion:
    code_context = _read_code_window(finding.file, repo_path, finding.line)
    prompt_text = (
        load_node_prompt("fix_suggestion")
        .replace("__FINDING_JSON__", finding.model_dump_json())
        .replace("__CODE_CONTEXT__", code_context)
    )
    structured_llm = get_llm(temperature=0.0).with_structured_output(_LlmFixOutput)
    output: _LlmFixOutput = invoke_structured_with_retry(
        structured_llm,
        [
            SystemMessage(content=prompt_text),
            HumanMessage(content="Suggest a minimal fix for this finding, or decline."),
        ],
    )

    return FixSuggestion(
        finding_id=finding.id,
        suggestion_source="llm_suggested" if output.diff_text else "none",
        diff_text=output.diff_text,
        confidence=output.confidence,
        reason=output.reason,
    )
