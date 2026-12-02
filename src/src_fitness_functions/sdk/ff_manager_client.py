"""Колбэк внешней проверки в FF Manager.

Асинхронная проверка (``method_synchronous=false``) получает ``callId``
входящим POST и обязана вернуть результат отдельным запросом
``POST {FF_MANAGER_URL}/api/v1/ff/webhook`` с тем же ``callId``.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

import httpx

from src_fitness_functions.config import settings

logger = logging.getLogger(__name__)

_WEBHOOK_PATH = "/api/v1/ff/webhook"
_RETRY_COUNT = 2
_MAX_BACKOFF_SECONDS = 5.0


class FFManagerClientError(RuntimeError):
    """FF Manager недоступен или вернул ошибку на webhook."""


class FFManagerClient:
    def __init__(
        self,
        *,
        base_url: Optional[str] = None,
        timeout: int = 30,
    ) -> None:
        url = base_url if base_url is not None else settings.ff_manager_url
        self.base_url = str(url or "").strip().rstrip("/")
        self.timeout = int(timeout)

    def is_configured(self) -> bool:
        return bool(self.base_url)

    async def post_webhook(
        self,
        *,
        call_id: str,
        is_check: bool,
        details: Any,
        count_detail: Optional[int] = None,
        success_detail: Optional[int] = None,
    ) -> None:
        """Отправляет результат проверки; бросает ``FFManagerClientError``."""
        if not self.is_configured():
            raise FFManagerClientError("FF_MANAGER_URL is not configured")

        body: dict[str, Any] = {
            "callId": str(call_id),
            "isCheck": bool(is_check),
            "details": details,
        }
        if count_detail is not None:
            body["countDetail"] = int(count_detail)
        if success_detail is not None:
            body["successDetail"] = int(success_detail)

        url = f"{self.base_url}{_WEBHOOK_PATH}"
        last_error: Optional[Exception] = None
        for attempt in range(1, _RETRY_COUNT + 2):
            try:
                async with httpx.AsyncClient(
                    timeout=httpx.Timeout(self.timeout)
                ) as client:
                    response = await client.post(url, json=body)
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "FF Manager webhook failed callId=%s attempt=%s: %s",
                    call_id,
                    attempt,
                    exc,
                )
            else:
                if response.status_code < 400:
                    logger.info(
                        "FF Manager webhook sent callId=%s isCheck=%s rows=%s",
                        call_id,
                        is_check,
                        count_detail,
                    )
                    return
                last_error = FFManagerClientError(
                    f"FF Manager HTTP {response.status_code}: "
                    f"{response.text[:200]}"
                )
                logger.warning(
                    "FF Manager webhook HTTP error callId=%s attempt=%s status=%s",
                    call_id,
                    attempt,
                    response.status_code,
                )

            if attempt <= _RETRY_COUNT:
                await asyncio.sleep(
                    min(2.0 ** (attempt - 1), _MAX_BACKOFF_SECONDS)
                )

        raise FFManagerClientError(
            f"FF Manager webhook failed for callId={call_id}: {last_error}"
        )


_ff_manager_client: Optional[FFManagerClient] = None


def get_ff_manager_client() -> FFManagerClient:
    global _ff_manager_client
    if _ff_manager_client is None:
        _ff_manager_client = FFManagerClient()
    return _ff_manager_client
