"""Azure OpenAI wrapper: concurrency cap, retries, error mapping, token usage."""
import asyncio
import logging
import random
import time

import openai

from backend import config
from backend.logging_setup import Metrics, log_event


class LLMError(Exception):
    """A failure that can be reported to the client with a stable code."""

    def __init__(self, code: str, status: int, message: str):
        super().__init__(message)
        self.code, self.status, self.message = code, status, message


def _classify(error: Exception) -> tuple[LLMError, bool]:
    """Map an SDK error to (client error, retryable)."""
    if isinstance(error, openai.RateLimitError):
        return LLMError("rate_limited", 429, "The service is busy. Please try again shortly."), True
    if isinstance(error, openai.APITimeoutError):
        return LLMError("timeout", 504, "The model took too long to answer."), True
    if isinstance(error, openai.APIConnectionError):
        return LLMError("unreachable", 502, "Could not reach the model service."), True
    if isinstance(error, openai.BadRequestError) and error.code == "content_filter":
        return LLMError("content_filter", 400, "The message was blocked by the content filter."), False
    if isinstance(error, openai.InternalServerError):
        return LLMError("model_error", 502, "The model service failed."), True
    return LLMError("model_error", 502, "The model request was rejected."), False


def _retry_delay(error: Exception, attempt: int) -> float:
    response = getattr(error, "response", None)
    try:
        delay = float(response.headers.get("retry-after"))
    except (AttributeError, TypeError, ValueError):
        delay = 2 ** attempt + random.random()
    return min(delay, config.MAX_RETRY_DELAY_SECONDS)


class LLMClient:
    def __init__(self, client, metrics: Metrics, max_concurrent_calls: int):
        self._client = client
        self._metrics = metrics
        self._slots = asyncio.Semaphore(max_concurrent_calls)

    async def chat(self, *, deployment: str, messages: list[dict], phase: str, **options):
        """Return the first choice of a chat completion."""
        for attempt in range(config.MAX_RETRIES + 1):
            started = time.perf_counter()
            try:
                async with self._slots:
                    response = await self._client.chat.completions.create(
                        model=deployment, messages=messages, max_tokens=config.MAX_OUTPUT_TOKENS, **options)
                break
            except openai.OpenAIError as error:
                mapped, retryable = _classify(error)
                if not retryable or attempt == config.MAX_RETRIES:
                    self._metrics.errors[mapped.code] += 1
                    log_event("model_call_failed", logging.ERROR, phase=phase, error_type=type(error).__name__,
                              code=mapped.code, status=getattr(error, "status_code", None))
                    raise mapped from error
                delay = _retry_delay(error, attempt)
                self._metrics.events["retry"] += 1
                log_event("retry", logging.WARNING, phase=phase, attempt=attempt + 1,
                          error_type=type(error).__name__, delay_seconds=round(delay, 1))
                await asyncio.sleep(delay)

        choice = response.choices[0] if response.choices else None
        usage = response.usage
        details = getattr(usage, "prompt_tokens_details", None)
        tokens = {
            "prompt": getattr(usage, "prompt_tokens", 0) or 0,
            "completion": getattr(usage, "completion_tokens", 0) or 0,
            "cached": getattr(details, "cached_tokens", 0) or 0,
        }
        self._metrics.tokens.update(tokens)
        log_event("model_call", phase=phase, deployment=deployment,
                  latency_seconds=round(time.perf_counter() - started, 2),
                  finish_reason=getattr(choice, "finish_reason", None), tokens=tokens)

        if choice is None or choice.finish_reason == "content_filter":
            self._metrics.errors["content_filter"] += 1
            raise LLMError("content_filter", 400, "The reply was blocked by the content filter.")
        if not choice.message.content and not choice.message.tool_calls:
            self._metrics.errors["empty_reply"] += 1
            raise LLMError("model_error", 502, "The model returned an empty reply.")
        return choice
