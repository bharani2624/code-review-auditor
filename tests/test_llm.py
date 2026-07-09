from unittest.mock import MagicMock, patch

import pytest

from auditor.llm import get_llm


@patch("auditor.llm.settings")
def test_get_llm_defaults_to_gemini(mock_settings):
    mock_settings.llm_provider = "gemini"
    mock_settings.gemini_api_key = "fake-key"
    mock_settings.gemini_model = "gemini-2.5-flash"

    with patch("langchain_google_genai.ChatGoogleGenerativeAI") as mock_cls:
        mock_cls.return_value = MagicMock()
        llm = get_llm()

    mock_cls.assert_called_once_with(model="gemini-2.5-flash", temperature=0.0, google_api_key="fake-key")
    assert llm is mock_cls.return_value


@patch("auditor.llm.settings")
def test_get_llm_raises_when_gemini_key_missing(mock_settings):
    mock_settings.llm_provider = "gemini"
    mock_settings.gemini_api_key = None

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        get_llm()


@patch("auditor.llm.settings")
def test_get_llm_selects_groq_via_provider_setting(mock_settings):
    mock_settings.llm_provider = "groq"
    mock_settings.groq_api_key = "fake-groq-key"
    mock_settings.groq_model = "llama-3.3-70b-versatile"

    with patch("langchain_groq.ChatGroq") as mock_cls:
        mock_cls.return_value = MagicMock()
        llm = get_llm()

    mock_cls.assert_called_once_with(
        model="llama-3.3-70b-versatile", temperature=0.0, api_key="fake-groq-key"
    )
    assert llm is mock_cls.return_value


@patch("auditor.llm.settings")
def test_get_llm_raises_when_groq_key_missing(mock_settings):
    mock_settings.llm_provider = "groq"
    mock_settings.groq_api_key = None

    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        get_llm()


@patch("auditor.llm.settings")
def test_get_llm_model_override_takes_precedence(mock_settings):
    mock_settings.llm_provider = "groq"
    mock_settings.groq_api_key = "fake-groq-key"
    mock_settings.groq_model = "llama-3.3-70b-versatile"

    with patch("langchain_groq.ChatGroq") as mock_cls:
        mock_cls.return_value = MagicMock()
        get_llm(model="some-other-model")

    mock_cls.assert_called_once_with(
        model="some-other-model", temperature=0.0, api_key="fake-groq-key"
    )
