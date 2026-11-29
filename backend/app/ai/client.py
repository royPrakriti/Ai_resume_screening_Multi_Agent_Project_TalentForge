"""Connection to the AI model: your Azure AI Foundry deployment, through LangChain.

Settings come from .env: AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_API_KEY, AZURE_OPENAI_API_VERSION,
AZURE_OPENAI_DEPLOYMENT. They are required, so the app does not start without them.
"""

import logging
from functools import lru_cache

import openai
from pydantic import BaseModel

from app.config import settings

logger = logging.getLogger(__name__)


class AIError(Exception):
    """The AI call failed after all retries. Agents turn this into a failed run or a fallback."""


def model_name() -> str:
    """Stored on every screening run so you can always see which model produced it."""
    return f"azure:{settings.AZURE_OPENAI_DEPLOYMENT}"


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
