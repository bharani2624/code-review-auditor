class ToolRunner:
    """Dispatch-by-type wrapper around subprocess-backed analysis tools."""

    def __init__(self, repo_path: str, timeout: int):
        self.repo_path = repo_path
        self.timeout = timeout

    def run(self, tool_type: str, file_paths: list[str]) -> dict:
        if tool_type == "ruff":
            return self._run_ruff(file_paths)
        return {"ok": False, "skipped_reason": f"unknown tool_type {tool_type}"}

    def _run_ruff(self, file_paths: list[str]) -> dict:
        from auditor.tools.ruff_tool import run_ruff

        return run_ruff(file_paths, self.repo_path, self.timeout).model_dump()
