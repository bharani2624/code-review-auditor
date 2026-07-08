from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import create_react_agent


def create_react_graph(
    model: BaseChatModel, tools: list[BaseTool], system_prompt: str
) -> CompiledStateGraph:
    """Thin wrapper over langgraph.prebuilt.create_react_agent - the standard,
    well-tested agent<->action loop. Deliberately used instead of hand-rolling
    niti-agents' custom graphs/react.py: same shape (agent node bound to tools
    via .bind_tools() -> conditional edge -> ToolNode -> back to agent -> END),
    less custom code to maintain.
    """
    return create_react_agent(model, tools, prompt=system_prompt)
