import time
from typing import Any

from auditor.logging_utils import get_logger

logger = get_logger("auditor.llm_utils")


def invoke_structured_with_retry(
    structured_llm: Any,
    messages: list,
    retries: int = 1,
    backoff_seconds: float = 1.0,
) -> Any:
    """Invoke a `.with_structured_output(...)`-wrapped LLM, retrying once on any failure
    (validation error, malformed JSON, transient API error - not distinguished, matching
    niti-agents' own blanket except-Exception convention). Re-raises on final failure so
    the caller node decides the fallback.
    """
    attempts = retries + 1
    last_exception: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            return structured_llm.invoke(messages)
        except Exception as e:
            last_exception = e
            if attempt < attempts:
                logger.warning(
                    "structured LLM call failed (attempt %d/%d): %s; retrying in %.1fs",
                    attempt, attempts, e, backoff_seconds,
                )
                time.sleep(backoff_seconds)
            else:
                logger.error(
                    "structured LLM call failed after %d attempt(s): %s", attempts, e
                )

    raise last_exception
