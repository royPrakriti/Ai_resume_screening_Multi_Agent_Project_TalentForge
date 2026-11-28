"""Connection to the AI model (Azure AI Foundry deployment via LangChain).

AI_PROVIDER=azure -> real model, settings from .env (endpoint, key, API version, deployment name).
AI_PROVIDER=fake  -> no AI service at all; each agent uses a simple built-in demo answer instead.
                     Used by the automated tests and for running the app before Azure is configured.
"""

import logging
from functools import lru_cache

import openai
from pydantic import BaseModel

from app.config import settings

logger = logging.getLogger(__name__)


class AIError(Exception):
    """The AI call failed after all retries. Agents turn this into a failed run or a fallback."""


def is_fake() -> bool:
    return settings.AI_PROVIDER.strip().lower() == "fake"


def model_name() -> str:
    """Stored on every screening run so you can always see which model produced it."""
    if is_fake():
        return "fake-demo"
    return f"azure:{settings.AZURE_OPENAI_DEPLOYMENT}"


def _check_azure_settings() -> None:
    missing = [name for name in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY",
                                 "AZURE_OPENAI_API_VERSION", "AZURE_OPENAI_DEPLOYMENT")
               if not getattr(settings, name)]
    if missing:
        raise AIError(f"Azure AI settings missing in .env: {', '.join(missing)}")


@lru_cache
def _chat_model(timeout: int):
    from langchain_openai import AzureChatOpenAI

    return AzureChatOpenAI(
        azure_endpoint=settings.AZURE_OPENAI_ENDPOINT,
        api_key=settings.AZURE_OPENAI_API_KEY,
        api_version=settings.AZURE_OPENAI_API_VERSION,
        azure_deployment=settings.AZURE_OPENAI_DEPLOYMENT,
        timeout=timeout,
        # The OpenAI client retries timeouts, rate limits (429) and server errors (5xx) itself,
        # with increasing waits (CONTRACTS.md section 5.5)
        max_retries=settings.AI_MAX_RETRIES,
    )


def invoke_structured(schema: type[BaseModel], system_prompt: str, user_prompt: str, timeout: int) -> BaseModel:
    """Call the model and return a validated object of `schema`. Raises AIError on failure."""
    _check_azure_settings()
    runnable = _chat_model(timeout).with_structured_output(schema, method="json_schema", strict=True)
    messages = [("system", system_prompt), ("human", user_prompt)]

    last_problem = None
    for attempt in (1, 2):  # malformed output is retried once
        try:
            result = runnable.invoke(messages)
            return result if isinstance(result, schema) else schema.model_validate(result)
        except openai.APIError as exc:
            # Already retried by the client; report a short reason (never the API key)
            raise AIError(f"AI service error: {type(exc).__name__}") from exc
        except Exception as exc:
            last_problem = exc
            logger.warning("AI returned unusable output (attempt %s): %s", attempt, type(exc).__name__)
    raise AIError(f"AI returned malformed output twice ({type(last_problem).__name__})")
