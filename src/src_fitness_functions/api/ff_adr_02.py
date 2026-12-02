"""ADR.02: проверка через LLM, какие назначенные НФТ реализуют ADR.

Проверка асинхронная по правилам FF Manager: входящий POST принимается сразу
(202), а результат отправляется отдельным колбэком
``POST {FF_MANAGER_URL}/api/v1/ff/webhook`` с тем же ``callId``.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from routers.errors import INTERNAL_CHECKS_ERROR, ServiceError
from src_fitness_functions.beeatlas_api import (
    get_beeatlas_api,
    get_workspace_json_cached,
)
from src_fitness_functions.config import settings
from src_fitness_functions.sdk.adr_nfr_utils import analyze_adr_nfr_workspace
from src_fitness_functions.sdk.ff_manager_client import (
    FFManagerClient,
    get_ff_manager_client,
)
from src_fitness_functions.sdk.llm_client import get_llm_client

logger = logging.getLogger(__name__)

router = APIRouter(tags=["/api/v1/ff/adr02"])

LLM_ERROR_PREFIX = "Ошибка взаимодействия с LLM"
LLM_NOT_CONFIGURED = (
    f"{LLM_ERROR_PREFIX}: не заданы LLM_API_URL/LLM_API_KEY"
)
FF_MANAGER_NOT_CONFIGURED = (
    "Ошибка взаимодействия с FF Manager: не задан URL FF Manager "
    "(FF_MANAGER_URL или INTEGRATION_FF_MANAGER_URL)"
)


# ── Pydantic-модели ──────────────────────────────────────────────────────────


class Adr02Request(BaseModel):
    """Тело запроса к эндпоинту ADR.02 (контракт FF Manager)."""
    callId: UUID = Field(..., description="UUID вызова от FF Manager")
    productCode: str = Field(..., description="Мнемоника продукта (поле app из run)")
    branch: Optional[str] = Field(
        None, description="Ветка продукта; результат webhook пишется в неё же"
    )


class Adr02Detail(BaseModel):
    """Реализованная связка ADR → НФТ или отметка об её отсутствии."""
    adr_code: str = Field(..., description="Код ADR")
    adr_name: str = Field(..., description="Наименование ADR")
    nfr_code: str = Field(
        "", description="Код НФТ; пусто, если связей с НФТ не найдено"
    )
    nfr_name: str = Field(
        "", description="Наименование НФТ; пусто, если связей не найдено"
    )
    check: str = Field(
        "True", description="Признак найденной связи ADR–НФТ"
    )
    implementation: str = Field(
        ...,
        description=(
            "Как ADR реализует НФТ либо пояснение, что связи не найдены"
        ),
    )


class Adr02AcceptedResponse(BaseModel):
    """Ответ на первый POST: вызов принят, результат придёт webhook'ом."""
    callId: UUID = Field(..., description="Должен совпадать с callId из запроса")
    status: str = Field(
        default="accepted", description="Статус приёма вызова"
    )


# ── Эндпоинт ─────────────────────────────────────────────────────────────────


@router.post(
    "/api/v1/ff/adr02",
    response_model=Adr02AcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def adr02_check(
    body: Adr02Request,
    background_tasks: BackgroundTasks,
    docId: Optional[int] = Query(
        None, description="Идентификатор документа (опционально)"
    ),
):
    """
    ADR.02: LLM определяет, какие назначенные продукту НФТ реализуют его ADR.

    Работает как асинхронная внешняя проверка FF Manager: сразу возвращает
    ``202``, а результат (включая ошибку взаимодействия с LLM) отправляет на
    ``POST {FF_MANAGER_URL}/api/v1/ff/webhook`` с тем же ``callId``.

    ``isCheck=true`` только если найдена хотя бы одна пара ADR–НФТ. Если ни
    одна НФТ не найдена (в том числе у продукта нет назначенных НФТ), результат
    ``isCheck=false``; в ``details`` при наличии ADR остаются строки «связи не
    найдены».
    """
    logger.info(
        "ADR.02 — callId=%s productCode=%s docId=%s",
        body.callId,
        body.productCode,
        docId,
    )

    if docId is None:
        return JSONResponse(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            content={
                "callId": str(body.callId),
                "isCheck": False,
                "details": "Not implemented: docId is required",
                "countDetail": 0,
                "successDetail": 0,
            },
        )

    try:
        data: Dict[str, Any] = await asyncio.to_thread(
            get_workspace_json_cached, docId
        )
    except HTTPException as e:
        if e.status_code == status.HTTP_404_NOT_FOUND:
            logger.error("Document not found: docId=%s", docId)
            return JSONResponse(
                status_code=status.HTTP_404_NOT_FOUND,
                content={
                    "callId": str(body.callId),
                    "isCheck": False,
                    "details": f"Not found: document {docId} not found",
                    "countDetail": 0,
                    "successDetail": 0,
                },
            )
        raise

    if not get_llm_client().is_configured():
        logger.error("ADR.02 rejected: LLM is not configured")
        raise ServiceError(status.HTTP_503_SERVICE_UNAVAILABLE, LLM_NOT_CONFIGURED)

    ff_manager = get_ff_manager_client()
    if not ff_manager.is_configured():
        logger.error("ADR.02 rejected: FF Manager URL is not configured")
        raise ServiceError(
            status.HTTP_503_SERVICE_UNAVAILABLE, FF_MANAGER_NOT_CONFIGURED
        )

    background_tasks.add_task(
        _run_adr02,
        call_id=str(body.callId),
        product_code=body.productCode,
        data=data,
        ff_manager=ff_manager,
    )
    return Adr02AcceptedResponse(callId=body.callId)


# ── Фоновая обработка и webhook ──────────────────────────────────────────────


_PROMPT_PREFIX_RE = re.compile(r"^LLM call failed for prompt=adr02:[^:]+:\s*")
_MAX_REASON_CHARS = 200
_MAX_ERROR_CODES = 10


def _llm_error_details(errors: List[Dict[str, str]]) -> str:
    """Текст ошибки для webhook: явно про LLM и какие ADR не проверены."""
    reasons: List[str] = []
    for error in errors:
        reason = str(error.get("reason") or "").strip()
        # Убираем повторяющийся префикс «prompt=adr02:<код>», чтобы в тексте
        # осталась только причина сбоя.
        reason = _PROMPT_PREFIX_RE.sub("", reason)[:_MAX_REASON_CHARS]
        if reason and reason not in reasons:
            reasons.append(reason)

    text = f"{LLM_ERROR_PREFIX}: {'; '.join(reasons) or 'неизвестная ошибка'}"
    codes = [str(error.get("adr_code")) for error in errors]
    if codes:
        shown = ", ".join(codes[:_MAX_ERROR_CODES])
        if len(codes) > _MAX_ERROR_CODES:
            shown += f" и ещё {len(codes) - _MAX_ERROR_CODES}"
        text += f". Не удалось проверить ADR: {shown}"
    return text[:500]


async def _send_webhook(
    ff_manager: FFManagerClient,
    *,
    call_id: str,
    is_check: bool,
    details: Any,
    count_detail: Optional[int] = None,
    success_detail: Optional[int] = None,
) -> None:
    try:
        await ff_manager.post_webhook(
            call_id=call_id,
            is_check=is_check,
            details=details,
            count_detail=count_detail,
            success_detail=success_detail,
        )
    except Exception as e:
        logger.error("ADR.02: webhook failed callId=%s: %s", call_id, e)


async def _run_adr02(
    *,
    call_id: str,
    product_code: str,
    data: Dict[str, Any],
    ff_manager: FFManagerClient,
) -> None:
    """Фоновая проверка: ADR × НФТ, затем колбэк в FF Manager."""
    try:
        nfrs = await asyncio.to_thread(
            get_beeatlas_api().fetch_product_nfrs, product_code
        )
        rows, errors = await analyze_adr_nfr_workspace(
            data,
            product_code,
            nfrs=nfrs,
            llm=get_llm_client(),
            max_adrs=settings.adr02_max_adrs,
            concurrency=settings.adr02_concurrency,
        )
    except Exception:
        logger.exception("ADR.02 background failed callId=%s", call_id)
        await _send_webhook(
            ff_manager,
            call_id=call_id,
            is_check=False,
            details=INTERNAL_CHECKS_ERROR,
            count_detail=0,
            success_detail=0,
        )
        return

    if errors:
        await _send_webhook(
            ff_manager,
            call_id=call_id,
            is_check=False,
            details=_llm_error_details(errors),
            count_detail=0,
            success_detail=0,
        )
        return

    matched = sum(1 for row in rows if row.get("nfr_code"))
    if matched == 0:
        logger.info(
            "ADR.02: ни одной реализации НФТ не найдено (callId=%s, product=%s)",
            call_id,
            product_code,
        )
    await _send_webhook(
        ff_manager,
        call_id=call_id,
        is_check=matched > 0,
        details=rows,
        count_detail=len(rows),
        success_detail=matched,
    )
