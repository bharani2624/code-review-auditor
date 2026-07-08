from langgraph.graph.state import CompiledStateGraph

from auditor.llm import get_llm
from auditor.models.batch import SubAgentId
from auditor.prompts.loader import load_worker_prompt
from auditor.tools.worker_tools import WORKER_TOOL_BUILDERS
from auditor.workers.react_agent import create_react_graph


def get_worker_graph(sub_agent_id: SubAgentId, repo_path: str, timeout: int) -> CompiledStateGraph:
    """Build the ReAct sub-agent graph for one capability. No tenant_id -
    this project has no multi-tenancy, unlike niti-agents' version.
    """
    builder = WORKER_TOOL_BUILDERS[sub_agent_id]
    tool_fn = builder(repo_path, timeout)
    system_prompt = load_worker_prompt(sub_agent_id)
    model = get_llm()
    return create_react_graph(model, [tool_fn], system_prompt)
