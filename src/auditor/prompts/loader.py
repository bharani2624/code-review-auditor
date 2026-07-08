"""Single place to load prompt text from prompts/ directory.

Scopes: nodes (orchestrator, aggregator, writer), workers (ReAct sub-agents).
"""

from pathlib import Path

_PROMPTS_ROOT = Path(__file__).resolve().parent


def load_node_prompt(name: str) -> str:
    """Load prompt text for a graph node from prompts/nodes/{name}.xml."""
    path = _PROMPTS_ROOT / "nodes" / f"{name}.xml"
    if not path.exists():
        raise ValueError(f"No node prompt: {name}")
    return path.read_text()


def load_worker_prompt(name: str) -> str:
    """Load prompt text for a ReAct sub-agent from prompts/workers/{name}.xml."""
    path = _PROMPTS_ROOT / "workers" / f"{name}.xml"
    if not path.exists():
        raise ValueError(f"No worker prompt: {name}")
    return path.read_text()
