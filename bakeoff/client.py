"""One chat call with a timeout, bounded retries (429/5xx/timeouts/malformed body) and measured latency.

TODO: implement ChatClient.chat. You may reuse your `robust-client` exercise (llm_client.py).
"""

from __future__ import annotations

import json
import math
import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx
from openai import (
    APIConnectionError,
    APIResponseValidationError,
    APIStatusError,
    APITimeoutError,
    OpenAI,
)


@dataclass(frozen=True, slots=True)
class CallResult:
    content: str
    input_tokens: int  # usage.prompt_tokens reported by the API
    output_tokens: int  # usage.completion_tokens reported by the API
    latency_ms: float  # wall time of the whole call, retries included
    attempts: int


class CallError(Exception):
    """Raised when a call fails for good (non-retryable error, or max_attempts reached)."""

    def __init__(self, message: str, *, attempts: int, latency_ms: float) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.latency_ms = latency_ms

def backoff_delay(attempt: int, *, base_delay_s: float, max_delay_s: float) -> float:
    """Full-jitter exponential backoff after the ``attempt``-th failure (1-based)."""
    if attempt < 1:
        raise ValueError("attempt must be >= 1")
    if base_delay_s < 0 or max_delay_s < 0:
        raise ValueError("Delays must be >= 0")
    cap = min(max_delay_s, base_delay_s * 2 ** (attempt - 1))
    return random.Random().uniform(0, cap)


def retry_after_seconds(headers: Mapping[str, str] | httpx.Headers | None) -> float | None:
    """Seconds the server asked us to wait: ``retry-after-ms`` first, then ``Retry-After`` (seconds)."""
    # TODO
    if not headers:
        return None

    normalized = {k.lower(): v.strip() for k, v in headers.items()}

    retry_ms = normalized.get("retry-after-ms")
    if retry_ms is not None:
        try:
            value = float(retry_ms)
            if math.isfinite(value) and value >= 0:
                return value / 1000.0
        except (ValueError, TypeError):
            pass

    retry_after = normalized.get("retry-after")
    if retry_after is not None:
        try:
            value = float(retry_after)
            if math.isfinite(value) and value >= 0:
                return value
        except (ValueError, TypeError):
            pass

    return None


def _token_count(usage: Any, field: str) -> int:
    """Integer token count from ``usage``, or ``ValueError`` when the body is unusable."""
    if usage is None:
        raise ValueError("response has no usage")
    value = getattr(usage, field, None)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"usage.{field} is not a non-negative integer")
    return value


def completion_parts(response: Any) -> tuple[str, int, int]:
    """Answer text and token counts. ``ValueError`` means the body is malformed."""
    choices = getattr(response, "choices", None)
    if not choices:
        raise ValueError("response has no choices")
    message = getattr(choices[0], "message", None)
    if message is None:
        raise ValueError("response choice has no message")
    content = getattr(message, "content", None)
    if content is None:
        text = ""
    elif isinstance(content, str):
        text = content
    else:
        raise ValueError("message content is not a string")
    usage = getattr(response, "usage", None)
    return text, _token_count(usage, "prompt_tokens"), _token_count(usage, "completion_tokens")


class ChatClient:
    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        timeout_s: float,
        max_attempts: int,
        headers: Mapping[str, str] | None = None,
        base_delay_s: float = 0.5,
        max_delay_s: float = 8.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        # TODO: should the SDK retry on its own? (Read the subject: one request per attempt.)
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self._client = OpenAI(
            base_url=base_url,
            api_key=api_key,
            timeout=timeout_s,
            default_headers=dict(headers or {}),
            max_retries=0,
        )
        self.timeout_s = timeout_s
        self.max_attempts = max_attempts
        self.base_delay_s = base_delay_s
        self.max_delay_s = max_delay_s
        self._sleep = sleep

    def chat(self, model: str, prompt: str, params: Mapping[str, Any]) -> CallResult:
        """Send ``prompt`` as one user message. Retry 429, 5xx, timeouts and malformed bodies; never 4xx."""
        # TODO: retry loop with Retry-After / exponential backoff with jitter, CallError on failure,
        # token counts from response.usage, latency with time.perf_counter().
        start = time.perf_counter()

        for attempt in range(1, self.max_attempts + 1):
            last_error: Exception | None = None
            retry_headers = None
            try:
                # model, messages and timeout belong to this call. A params
                # entry with the same name must not raise TypeError and abort the run.
                response = self._client.chat.completions.create(
                    **{
                        **params,
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "timeout": self.timeout_s,
                    },
                )
                content, input_tokens, output_tokens = completion_parts(response)

                return CallResult(
                    content=content,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
                    attempts=attempt,
                )

            except (APITimeoutError,
                    APIConnectionError,
                    json.JSONDecodeError,
                    APIResponseValidationError,
                    ValueError,
                    IndexError,
                    AttributeError,
                    TypeError,
                    KeyError) as error:
                last_error = error

            except APIStatusError as error:
                last_error = error

                if error.status_code != 429 and not 500 <= error.status_code < 600:
                    raise CallError(
                        message=str(last_error),
                        attempts=attempt,
                        latency_ms=round((time.perf_counter() - start) * 1000.0, 3)
                    ) from error

                retry_headers = error.response.headers

            if attempt >= self.max_attempts:
                raise CallError(
                     message=str(last_error),
                     attempts=attempt,
                     latency_ms=round((time.perf_counter() - start) * 1000.0, 3)
                ) from last_error

            # Server-provided delay takes precedence.
            delay = retry_after_seconds(retry_headers)

            # Otherwise use full-jitter exponential backoff.
            if delay is None:
                delay = backoff_delay(attempt, base_delay_s=self.base_delay_s, max_delay_s=self.max_delay_s)


            self._sleep(delay)
