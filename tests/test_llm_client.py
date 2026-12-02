"""Тесты клиента корпоративной LLM."""

from __future__ import annotations

import asyncio

import pytest

from src_fitness_functions.sdk.llm_client import (
    LLMClient,
    LLMClientError,
    _extract_content,
)


def _run(coro):
    return asyncio.run(coro)


class FakeResponse:
    def __init__(self, payload, status_code=200, text=""):
        self._payload = payload
        self.status_code = status_code
        self.text = text or str(payload)

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def test_client_builds_full_url():
    client = LLMClient(
        api_url="https://llm.test/api/v3",
        api_key="token",
        model="Qwen3.8-27B",
        retry_count=0,
    )
    assert client.is_configured() is True
    assert client._url == "https://llm.test/api/v3/chat/completions"


def test_client_without_key_is_not_configured():
    client = LLMClient(api_url="https://llm.test/api/v3", api_key="")
    assert client.is_configured() is False
    with pytest.raises(LLMClientError):
        _run(client.acomplete(system_prompt="s", user_prompt="u"))


def test_acomplete_returns_content_and_sends_expected_body():
    client = LLMClient(
        api_url="https://llm.test/api/v3",
        api_key="token",
        model="model-x",
        max_tokens=123,
        temperature=0.1,
        retry_count=0,
    )
    calls = []

    async def fake_post(body):
        calls.append(body)
        return FakeResponse(
            {"choices": [{"message": {"content": '{"implemented": []}'}}]}
        )

    client._post = fake_post
    content = _run(client.acomplete(system_prompt="sys", user_prompt="usr"))

    assert content == '{"implemented": []}'
    body = calls[0]
    assert body["model"] == "model-x"
    assert body["max_tokens"] == 123
    assert body["temperature"] == 0.1
    assert body["messages"] == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "usr"},
    ]
    assert body["chat_template_kwargs"] == {"enable_thinking": False}


def test_acomplete_raises_after_http_error():
    client = LLMClient(
        api_url="https://llm.test/api/v3",
        api_key="token",
        retry_count=0,
    )

    async def fake_post(body):
        return FakeResponse({"error": "boom"}, status_code=500, text="boom")

    client._post = fake_post
    with pytest.raises(LLMClientError, match="HTTP 500"):
        _run(client.acomplete(system_prompt="s", user_prompt="u"))


def test_extract_content_handles_missing_data():
    assert _extract_content(None) == ""
    assert _extract_content({}) == ""
    assert _extract_content({"choices": [{}]}) == ""
    assert _extract_content({"choices": [{"message": {"content": None}}]}) == ""
