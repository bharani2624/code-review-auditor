from auditor.logging_utils import get_logger
from auditor.models.findings import AggregatedFinding, Finding
from auditor.models.history import GitHistorySignal
from auditor.state import AuditState

logger = get_logger("auditor.nodes.aggregator")

_SEVERITY_RANK = {"error": 2, "warning": 1, "info": 0}
_TOOL_BASE_CONFIDENCE = {"ruff": 0.5, "eslint": 0.5, "semgrep": 0.6}
_STYLE_TOOLS = {"ruff", "eslint"}
_SECURITY_TOOLS = {"semgrep"}

# risk_note values produced by git_history_tool → how much confidence to add
_RISK_BOOST = {
    "recurring fix history": 0.3,
    "frequently modified": 0.15,
}


# Input:  [Finding(severity="warning"), Finding(severity="error"), ...]
# Output: "error"  (whichever severity has the highest rank)
def _highest_severity(findings: list[Finding]) -> str:
    return max((f.severity for f in findings), key=lambda s: _SEVERITY_RANK[s])


# Input:  {"ruff", "semgrep"}
# Output: "security"  (semgrep present → security wins over style)
# Input:  {"ruff"}
# Output: "style"
def _category(source_tools: set[str]) -> str:
    if source_tools & _SECURITY_TOOLS:
        return "security"
    if source_tools & _STYLE_TOOLS:
        return "style"
    return "other"


# Input:  file="app.py",
#         signals_by_file={"app.py": GitHistorySignal(risk_note="recurring fix history", ...)}
# Output: 0.3
#
# Input:  file="utils.py", signals_by_file={"app.py": ...}   # no signal for utils.py
# Output: 0.0
def _git_history_boost(file: str, signals_by_file: dict[str, GitHistorySignal]) -> float:
    signal = signals_by_file.get(file)
    if not signal:
        return 0.0
    return _RISK_BOOST.get(signal.risk_note, 0.0)


# Input:  static_findings   = [{"file":"app.py","line":3,"rule_id":"F401","source_tool":"ruff",...}]
#         security_findings = [{"file":"app.py","line":3,"rule_id":"sec-rule","source_tool":"semgrep",...}]
#         git_history_signals = [{"file":"app.py","risk_note":"recurring fix history",...}]
#
# Step: concat static+security into one Finding list, group by (file, line),
#       merge same-location findings from different tools into one
#       AggregatedFinding, then boost confidence using any git-history signal
#       for that file (see _git_history_boost).
#
# Output: [
#   AggregatedFinding(
#     id="app.py:3:F401-sec-rule", file="app.py", line=3,
#     severity="error",                 # highest of the merged findings
#     message="unused import | dangerous call",
#     source_tools=["ruff","semgrep"],
#     confidence=1.0,                   # 0.5+0.6 base, capped 0.9, +0.3 boost, capped 1.0
#     category="security",              # semgrep present
#     raw_by_tool={"ruff": {...}, "semgrep": {...}},
#   ),
#   ...
# ]
def aggregate_findings(
    static_findings: list[dict],
    security_findings: list[dict],
    git_history_signals: list[dict],
) -> list[AggregatedFinding]:
    """Deterministic, rule-based cross-tool dedupe + confidence scoring.

    Merges findings from different tools that land on the same (file, line)
    into one AggregatedFinding, boosting confidence with any git-history risk
    signal for that file. No LLM call - this stage is fully rule-based and
    testable.
    """
    # Input:  static_findings  = [{"file":"app.py","line":3,"source_tool":"ruff",...}]
    #         security_findings = [{"file":"app.py","line":3,"source_tool":"semgrep",...}]
    # Step:   concatenate the two lists, then construct a typed Finding per dict
    # Output: [Finding(source_tool="ruff", ...), Finding(source_tool="semgrep", ...)]
    all_findings = [Finding(**f) for f in static_findings + security_findings]

    # Input:  git_history_signals = [
    #           {"file":"app.py","risk_note":"recurring fix history","touch_count":3,...}
    #         ]
    # Step:   key each signal by its "file" field so we can O(1)-lookup by path later
    # Output: {"app.py": GitHistorySignal(file="app.py", risk_note="recurring fix history", ...)}
    # Note:   if two signals share a file, the later one wins (last-write-wins dict)
    signals_by_file = {s["file"]: GitHistorySignal(**s) for s in git_history_signals}

    # Input:  all_findings above
    # Step:   bucket every finding under the key (file, line)
    # Example:
    #   Finding(file="app.py", line=3, source_tool="ruff")
    #   Finding(file="app.py", line=3, source_tool="semgrep")
    #   Finding(file="app.py", line=10, source_tool="ruff")
    # →
    #   {
    #     ("app.py", 3):  [ruff Finding, semgrep Finding],   ← will merge into 1 AggregatedFinding
    #     ("app.py", 10): [ruff Finding],                    ← stays as its own AggregatedFinding
    #   }
    grouped: dict[tuple[str, int], list[Finding]] = {}
    for finding in all_findings:
        grouped.setdefault((finding.file, finding.line), []).append(finding)

    aggregated: list[AggregatedFinding] = []
    for (file, line), findings in grouped.items():
        # Example for ("app.py", 3) with ruff + semgrep:
        #   source_tools = ["ruff", "semgrep"]
        #   rule_ids     = ["F401", "sec-rule"]
        source_tools = sorted({f.source_tool for f in findings})
        rule_ids = sorted({f.rule_id for f in findings if f.rule_id} or {"none"})

        # Confidence math (same example):
        #   base = min(0.5 + 0.6, 0.9) = 0.9          # tool bases, capped at 0.9
        #   boost = 0.3 if risk_note="recurring fix history" else 0.0
        #   confidence = min(0.9 + 0.3, 1.0) = 1.0    # then capped at 1.0
        base_confidence = min(sum(_TOOL_BASE_CONFIDENCE[t] for t in source_tools), 0.9)
        confidence = min(base_confidence + _git_history_boost(file, signals_by_file), 1.0)

        # Output AggregatedFinding for this (file, line):
        #   AggregatedFinding(
        #     id="app.py:3:F401-sec-rule",
        #     severity="error",          # highest of warning/error
        #     message="unused import | dangerous call",
        #     source_tools=["ruff","semgrep"],
        #     confidence=1.0,
        #     category="security",       # semgrep present
        #     raw_by_tool={"ruff": {...}, "semgrep": {...}},
        #   )
        aggregated.append(
            AggregatedFinding(
                id=f"{file}:{line}:{'-'.join(rule_ids)}",
                file=file,
                line=line,
                severity=_highest_severity(findings),
                message=" | ".join(dict.fromkeys(f.message for f in findings)),
                source_tools=source_tools,
                confidence=round(confidence, 2),
                category=_category(set(source_tools)),
                raw_by_tool={f.source_tool: f.raw for f in findings},
            )
        )

    return aggregated


def aggregator_node(state: AuditState) -> dict:
    # Input state keys (written earlier by synthesizer_node):
    #   static_findings, security_findings, git_history_signals
    # Output state key:
    #   aggregated_findings = [AggregatedFinding.model_dump(), ...]
    aggregated = aggregate_findings(
        state.get("static_findings", []),
        state.get("security_findings", []),
        state.get("git_history_signals", []),
    )
    logger.info(
        "aggregator merged %d raw finding(s) into %d aggregated finding(s)",
        len(state.get("static_findings", [])) + len(state.get("security_findings", [])),
        len(aggregated),
    )
    return {"aggregated_findings": [f.model_dump() for f in aggregated]}
