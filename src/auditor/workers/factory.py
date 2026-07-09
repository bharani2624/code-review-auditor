from langgraph.graph.state import CompiledStateGraph

from auditor.llm import get_llm
from auditor.models.batch import SubAgentId
from auditor.prompts.loader import load_worker_prompt
from auditor.tools.worker_tools import WORKER_TOOLS
from auditor.workers.react_agent import create_react_graph


# Input:  sub_agent_id="static_analysis"
#
# Step:
#   1. WORKER_TOOLS["static_analysis"] → [static_analysis_tool]  (an already
#      @tool-decorated function - repo_path/timeout aren't parameters here at
#      all, the tool reads them from context.py at call time, set by
#      run_batch_node before this sub-agent runs)
#   2. load_worker_prompt("static_analysis") → prompts/workers/static_analysis.xml text
#   3. create_react_graph(model, tools, system_prompt) → compiled ReAct graph
#
# Output: a CompiledStateGraph - call .invoke({"messages": [...]}) to run it
def get_worker_graph(sub_agent_id: SubAgentId) -> CompiledStateGraph:
    """Build the ReAct sub-agent graph for one capability. No tenant_id -
    this project has no multi-tenancy, unlike niti-agents' version.
    """
    tools = WORKER_TOOLS[sub_agent_id]
    system_prompt = load_worker_prompt(sub_agent_id)
    model = get_llm()
    return create_react_graph(model, tools, system_prompt)
