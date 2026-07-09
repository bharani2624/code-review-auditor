from langchain_core.language_models import BaseChatModel

from auditor.settings import settings


# Input:  settings.llm_provider="gemini" (default) or "groq" - selected via
#         LLM_PROVIDER env var / credentials/.env, never hardcoded.
#
# Both branches return a LangChain BaseChatModel supporting
# .with_structured_output(...) and tool calling (create_react_agent), so
# every call site in this codebase (orchestrator_node, writer_node,
# llm_fix_tool, workers/factory.py) works identically regardless of provider.
#
# Output: a ready-to-use chat model instance
def get_llm(model: str | None = None, temperature: float = 0.0) -> BaseChatModel:
    if settings.llm_provider == "groq":
        return _get_groq_llm(model, temperature)
    return _get_gemini_llm(model, temperature)


def _get_gemini_llm(model: str | None, temperature: float) -> BaseChatModel:
    from langchain_google_genai import ChatGoogleGenerativeAI

    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    return ChatGoogleGenerativeAI(
        model=model or settings.gemini_model,
        temperature=temperature,
        google_api_key=settings.gemini_api_key,
    )


def _get_groq_llm(model: str | None, temperature: float) -> BaseChatModel:
    from langchain_groq import ChatGroq

    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not set")
    return ChatGroq(
        model=model or settings.groq_model,
        temperature=temperature,
        api_key=settings.groq_api_key,
    )
