"""Registry mapping each ReAct sub-agent id to its tool list. Mirrors
niti-agents' agents/tools/worker_tools.py: import already-`@tool`-decorated
functions directly and list them per worker - no builder/factory layer.
"""

from auditor.tools.git_history_tool import git_history_tool
from auditor.tools.security_scan_tool import security_scan_tool
from auditor.tools.static_analysis_tool import static_analysis_tool

WORKER_TOOLS = {
    "static_analysis": [static_analysis_tool],
    "security_scan": [security_scan_tool],
    "git_history": [git_history_tool],
}
