"""Клиент корпоративной LLM (OpenAI-совместимый ``/chat/completions``).

Транспорт — ``httpx.AsyncClient``: ADR.02 обрабатывается асинхронно и
опрашивает LLM по всем ADR параллельно (с ограничением конкурентности).
Промпты и разбор ответа живут в ``adr_nfr_utils``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

import httpx

from src_fitness_functions.config import settings

logger = logging.getLogger(__name__)

# Сколько раз повторяем запрос, если LLM вернула пустой content.
_EMPTY_CONTENT_ATTEMPTS = 3
_MAX_BACKOFF_SECONDS = 10.0


class LLMClientError(RuntimeError):
    """LLM недоступна, не настроена или вернула пустой ответ."""


class LLMClient:
    def __init__(
        self,
        *,
        api_url: Optional[str] = None,
        model: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout: Optional[int] = None,
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        retry_count: Optional[int] = None,
        verify_ssl: Optional[bool] = None,
        enable_thinking: Optional[bool] = None,
    ) -> None:
        self.api_url = (api_url if api_url is not None else settings.llm_api_url).strip()
        self.model = model if model is not None else settings.llm_model
        self.api_key = (
            api_key if api_key is not None else settings.llm_api_key
        ).strip()
        self.timeout = int(
            timeout if timeout is not None else settings.llm_timeout_seconds
        )
        self.max_tokens = int(
            max_tokens if max_tokens is not None else settings.llm_max_tokens
        )
        self.temperature = float(
            temperature if temperature is not None else settings.llm_temperature
        )
        self.retry_count = int(
            retry_count if retry_count is not None else settings.llm_retry_count
        )
        self.verify_ssl = bool(
            verify_ssl if verify_ssl is not None else settings.llm_verify_ssl
        )
        self.enable_thinking = bool(
            enable_thinking
            if enable_thinking is not None
            else settings.llm_enable_thinking
        )

        parts = urlsplit(self.api_url)
        self._configured = bool(parts.scheme and parts.netloc and self.api_key)
        self._url = ""
        if self._configured:
            path = parts.path.rstrip("/")
            self._url = f"{parts.scheme}://{parts.netloc}{path}/chat/completions"
        else:
            logger.warning(
                "LLM не настроена: LLM_API_URL/LLM_API_KEY пусты"
            )

    def is_configured(self) -> bool:
        return self._configured

    def _request_body(
        self, system_prompt: str, user_prompt: str
    ) -> Dict[str, Any]:
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "chat_template_kwargs": {"enable_thinking": self.enable_thinking},
        }

    async def _post(self, body: Dict[str, Any]) -> httpx.Response:
        """Один HTTP-вызов LLM; выделен отдельно, чтобы подменять в тестах."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            verify=self.verify_ssl,
        ) as client:
            return await client.post(self._url, json=body, headers=headers)

    async def acomplete(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        prompt_name: str = "adr_nfr",
    ) -> str:
        """Возвращает текст ответа LLM или бросает ``LLMClientError``."""
        if not self._configured:
            raise LLMClientError("LLM is not configured")

        body = self._request_body(system_prompt, user_prompt)
        max_attempts = max(1, self.retry_count + 1)
        empty_attempts = 0
        last_error: Optional[Exception] = None

        for attempt in range(1, max_attempts + 1):
            started = time.monotonic()
            try:
                response = await self._post(body)
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "LLM request failed prompt=%s attempt=%s: %s",
                    prompt_name,
                    attempt,
                    exc,
                )
            else:
                if response.status_code >= 400:
                    last_error = LLMClientError(
                        f"LLM HTTP {response.status_code}: "
                        f"{response.text[:200]}"
                    )
                    logger.warning(
                        "LLM HTTP error prompt=%s attempt=%s status=%s",
                        prompt_name,
                        attempt,
                        response.status_code,
                    )
                else:
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        last_error = LLMClientError(
                            f"LLM returned non-JSON response: {exc}"
                        )
                    else:
                        content = _extract_content(payload)
                        logger.info(
                            "LLM response prompt=%s attempt=%s elapsed=%.1fs chars=%s",
                            prompt_name,
                            attempt,
                            time.monotonic() - started,
                            len(content),
                        )
                        if content.strip():
                            return content
                        empty_attempts += 1
                        last_error = LLMClientError("LLM returned empty content")
                        if empty_attempts >= _EMPTY_CONTENT_ATTEMPTS:
                            break

            if attempt < max_attempts:
                await asyncio.sleep(
                    min(2.0 ** (attempt - 1), _MAX_BACKOFF_SECONDS)
                )

        raise LLMClientError(
            f"LLM call failed for prompt={prompt_name}: {last_error}"
        )


def _extract_content(data: Any) -> str:
    if not isinstance(data, dict):
        return str(data or "")
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    return str(content) if content is not None else ""


_llm_client: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client
