"""Shared access to the local fake-llm simulator."""

from __future__ import annotations

import os

import httpx
import pytest

BASE_URL = os.environ.get("FAKE_LLM_BASE_URL", "http://127.0.0.1:8100/v1")
ADMIN_URL = BASE_URL.removesuffix("/v1")


@pytest.fixture(scope="session")
def fake_llm() -> str:
    """Base URL of a simulator started with ``FAKE_LLM_FIXTURES_DIR`` pointing at ``fixtures/``."""
    try:
        response = httpx.get(f"{ADMIN_URL}/healthz", timeout=2.0)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        pytest.fail(f"fake-llm is not running at {ADMIN_URL}: {exc}")
    return BASE_URL


def logged_requests(session: str) -> list[dict[str, object]]:
    response = httpx.get(f"{ADMIN_URL}/_admin/requests", params={"session": session}, timeout=5.0)
    response.raise_for_status()
    requests = response.json()["requests"]
    assert isinstance(requests, list)
    return requests
