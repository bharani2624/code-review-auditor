from typing import TypedDict


class AuditState(TypedDict, total=False):
    repo_path: str
    base_ref: str
    head_ref: str
    diff_result: dict
    current_batch: dict | None
    completed_batches: list[list[dict]]
    static_findings: list[dict]
    static_analysis_errors: list[str]
    security_findings: list[dict]
    security_scan_errors: list[str]
    git_history_signals: list[dict]
    git_history_errors: list[str]
    aggregated_findings: list[dict]
    fix_suggestions: list[dict]
    report_markdown: str
    run_log_path: str
