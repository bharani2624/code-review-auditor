"""Per-run context for tools to access repo_path/timeout without the LLM
supplying them as arguments. Mirrors niti-agents' src/utils/tenant_context.py:
ContextVars set once at the entry point, read internally by @tool functions.

Unlike niti-agents' single asyncio event loop, run_batch_node runs parallel
sub-agent tasks on real OS threads (ThreadPoolExecutor) - a plain ContextVar
set in the main thread is NOT visible inside those threads (each thread starts
with its own default context; only asyncio Tasks inherit a copy of the caller's
context automatically). So set_repo_path()/set_tool_timeout() must be called
from inside the code that actually runs on the worker thread (run_batch_node's
_run_task), not once upfront in the main thread - see the call site there.
"""

from contextvars import ContextVar

_repo_path_context: ContextVar[str | None] = ContextVar("repo_path", default=None)
_tool_timeout_context: ContextVar[int | None] = ContextVar("tool_timeout", default=None)


def set_repo_path(repo_path: str) -> None:
    _repo_path_context.set(repo_path)


def get_repo_path() -> str:
    repo_path = _repo_path_context.get()
    if not repo_path:
        raise RuntimeError(
            "repo_path not set in context. "
            "Ensure set_repo_path() is called before invoking a worker tool."
        )
    return repo_path


def set_tool_timeout(timeout: int) -> None:
    _tool_timeout_context.set(timeout)


def get_tool_timeout() -> int:
    timeout = _tool_timeout_context.get()
    if timeout is None:
        raise RuntimeError(
            "tool_timeout not set in context. "
            "Ensure set_tool_timeout() is called before invoking a worker tool."
        )
    return timeout


def clear_context() -> None:
    """Reset both ContextVars to unset. Mirrors niti-agents' clear_tenant_id() -
    mainly useful for test isolation, since ContextVar state otherwise persists
    for the lifetime of whichever thread set it."""
    _repo_path_context.set(None)
    _tool_timeout_context.set(None)
