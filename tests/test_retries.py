"""Retry rules: Retry-After, jittered backoff, and one HTTP request per attempt."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
import pytest

from bakeoff.client import (
    CallError,
    CallResult,
    ChatClient,
    backoff_delay,
    completion_parts,
    retry_after_seconds,
)
from bakeoff.config import BakeoffConfig, ModelConfig, Prices, Prompt
from bakeoff.runner import run_bakeoff
from tests.conftest import ADMIN_URL, logged_requests


def test_retry_after_prefers_milliseconds() -> None:
    headers = {"Retry-After": "5", "retry-after-ms": "250"}
    assert retry_after_seconds(headers) == 0.25


def test_retry_after_reads_seconds_when_milliseconds_are_absent() -> None:
    assert retry_after_seconds({"Retry-After": "2"}) == 2.0


def test_retry_after_ignores_missing_or_unparseable_headers() -> None:
    assert retry_after_seconds(None) is None
    assert retry_after_seconds({"retry-after-ms": "soon", "Retry-After": "later"}) is None


def test_backoff_stays_inside_the_full_jitter_cap() -> None:
    cap = min(8.0, 0.5 * 2 ** (3 - 1))
    for _ in range(20):
        delay = backoff_delay(3, base_delay_s=0.5, max_delay_s=8.0)
        assert 0.0 <= delay <= cap


def test_backoff_rejects_a_non_positive_attempt() -> None:
    with pytest.raises(ValueError, match="attempt"):
        backoff_delay(0, base_delay_s=0.5, max_delay_s=8.0)


def _client(base_url: str, session: str, sleeps: list[float], *, max_attempts: int = 4) -> ChatClient:
    return ChatClient(
        base_url=base_url,
        api_key="test",
        timeout_s=5,
        max_attempts=max_attempts,
        headers={"X-Fake-LLM-Session": session},
        sleep=sleeps.append,
    )


def test_flaky_fixture_retries_429_then_500_and_then_succeeds(fake_llm: str) -> None:
    session = f"flaky-{uuid.uuid4()}"
    sleeps: list[float] = []
    result = _client(fake_llm, session, sleeps).chat(
        "fake-llm-medium@bakeoff-flaky",
        "ping",
        {"temperature": 0, "max_tokens": 40},
    )
    requests = logged_requests(session)
    assert result.attempts == 3
    assert len(requests) == 3
    assert result.input_tokens > 0
    assert result.output_tokens > 0
    assert "ping" in result.content
    assert sleeps[0] == 0.0
    assert 0.0 <= sleeps[1] <= 1.0


def test_down_fixture_stops_after_max_attempts(fake_llm: str) -> None:
    session = f"down-{uuid.uuid4()}"
    sleeps: list[float] = []
    with pytest.raises(CallError) as caught:
        _client(fake_llm, session, sleeps).chat(
            "fake-llm-small@bakeoff-down",
            "ping",
            {"temperature": 0},
        )
    assert caught.value.attempts == 4
    assert caught.value.latency_ms >= 0
    assert len(logged_requests(session)) == 4
    assert len(sleeps) == 3


def test_other_4xx_is_not_retried(fake_llm: str) -> None:
    name = f"bakeoff-test-400-{uuid.uuid4().hex[:8]}"
    registered = httpx.post(
        f"{ADMIN_URL}/_admin/fixtures",
        json={"name": name, "errors": [400, None], "on_exhausted": "default"},
        timeout=5.0,
    )
    registered.raise_for_status()
    session = f"bad-{uuid.uuid4()}"
    sleeps: list[float] = []
    with pytest.raises(CallError) as caught:
        _client(fake_llm, session, sleeps).chat(
            f"fake-llm-medium@{name}",
            "ping",
            {"temperature": 0},
        )
    assert caught.value.attempts == 1
    assert sleeps == []
    assert len(logged_requests(session)) == 1


def _completion(
    *,
    content: object = "pong",
    prompt_tokens: object = 3,
    completion_tokens: object = 2,
    choices: object | None = None,
):
    message = SimpleNamespace(content=content)
    if choices is None:
        choices = [SimpleNamespace(message=message)]
    usage = None if prompt_tokens is None and completion_tokens is None else SimpleNamespace(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )
    return SimpleNamespace(choices=choices, usage=usage)


def test_completion_parts_rejects_a_body_that_has_no_usable_tokens() -> None:
    text, prompt_tokens, completion_tokens = completion_parts(_completion())
    assert (text, prompt_tokens, completion_tokens) == ("pong", 3, 2)
    assert completion_parts(_completion(content=None))[0] == ""
    for response in (
        _completion(choices=[]),
        _completion(prompt_tokens=None, completion_tokens=None),
        _completion(prompt_tokens="3"),
        _completion(content=["not", "a", "string"]),
    ):
        with pytest.raises(ValueError):
            completion_parts(response)


def test_unusable_completion_is_retried_and_then_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    client = ChatClient(
        base_url="http://127.0.0.1:9/v1",
        api_key="test",
        timeout_s=5,
        max_attempts=2,
        sleep=lambda _delay: None,
    )
    responses = [_completion(choices=[]), _completion()]
    calls: list[dict[str, object]] = []

    def create(**kwargs: object) -> object:
        calls.append(kwargs)
        return responses.pop(0)

    monkeypatch.setattr(client._client.chat.completions, "create", create)
    result = client.chat(
        "some-model",
        "ping",
        {"temperature": 0, "model": "ignored", "messages": [], "timeout": 1},
    )
    assert result.attempts == 2
    assert result.content == "pong"
    assert result.input_tokens == 3
    assert calls[0]["model"] == "some-model"
    assert calls[0]["messages"] == [{"role": "user", "content": "ping"}]
    assert calls[0]["timeout"] == 5

    responses.append(_completion(prompt_tokens="nope"))
    responses.append(_completion(completion_tokens=1.5))
    with pytest.raises(CallError) as caught:
        client.chat("some-model", "ping", {"temperature": 0})
    assert caught.value.attempts == 2


def test_a_failed_call_becomes_an_error_row_and_the_next_model_still_runs() -> None:
    class _Broken:
        def chat(self, model: str, prompt: str, params: object) -> CallResult:
            raise CallError("response has no choices", attempts=2, latency_ms=12.5)

    class _Fine:
        def chat(self, model: str, prompt: str, params: object) -> CallResult:
            return CallResult("ok", 4, 5, 10.0, 1)

    def factory(**kwargs: object) -> _Broken | _Fine:
        return _Broken() if str(kwargs["base_url"]).endswith("bad") else _Fine()

    config = BakeoffConfig(models=[
        ModelConfig(
            id="bad-model",
            kind="api",
            model="m",
            base_url="http://bad",
            prices_usd_per_mtok=Prices(input=1, output=1),
        ),
        ModelConfig(
            id="ok-model",
            kind="open_weight",
            model="m",
            base_url="http://ok",
            prices_usd_per_mtok=Prices(input=1, output=1),
        ),
    ])
    rows = run_bakeoff(
        [Prompt(id="p1", category="policy", prompt="hello")],
        config,
        client_factory=factory,
    )
    assert [
        (row.model_id, row.status, row.input_tokens, row.cost_usd, row.quality_score) for row in rows
    ] == [
        ("bad-model", "error", 0, 0.0, None),
        ("ok-model", "ok", 4, round((4 + 5) / 1_000_000, 8), 5),
    ]
    assert rows[0].error == "response has no choices"
    assert rows[0].attempts == 2
    assert rows[0].latency_ms == 12.5
