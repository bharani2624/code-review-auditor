"""Registry mapping each ReAct sub-agent id to the tool-builder function that
produces its (repo_path/timeout-bound) tool. Mirrors niti-agents'
agents/tools/worker_tools.py registry shape.
"""

from auditor.tools.git_history_tool import build_git_history_tool
from auditor.tools.security_scan_tool import build_security_scan_tool
from auditor.tools.static_analysis_tool import build_static_analysis_tool

WORKER_TOOL_BUILDERS = {
    "static_analysis": build_static_analysis_tool,
    "security_scan": build_security_scan_tool,
    "git_history": build_git_history_tool,
}
