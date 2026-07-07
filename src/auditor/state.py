from typing import TypedDict


class AuditState(TypedDict, total=False):
    repo_path: str
    base_ref: str
    head_ref: str
    diff_result: dict
    file_plans: list[dict]
    static_findings: list[dict]
    static_analysis_errors: list[str]
    run_log_path: str
