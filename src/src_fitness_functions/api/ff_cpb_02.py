import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src_fitness_functions.beeatlas_api import get_workspace_json_cached
from src_fitness_functions.sdk.capability_utils import analyze_cpb02_workspace

logger = logging.getLogger(__name__)

router = APIRouter(tags=["/api/v1/ff/cpb02"])


class Cpb02Request(BaseModel):
    """Тело запроса к эндпоинту CPB.02."""
    callId: UUID = Field(..., description="UUID вызова от FF Manager")
    productCode: str = Field(..., description="Мнемоника продукта (поле app из run)")


class Cpb02Detail(BaseModel):
    """Один элемент в списке деталей."""
    code: str = Field(..., description="Идентификатор связи или контейнера")
    name: str = Field(..., description="Краткое описание строки проверки")
    status: str = Field(..., description="Статус")
    check: bool = Field(..., description="Результат проверки")
    container_name: str = Field(default="", description="Имя контейнера")
    technical_capability: str = Field(...,
        description="Полные коды TC (CMDB.код) в контейнере",
    )
    external_callers: str = Field(
        ...,
        description="Внешний участник связи (один элемент — контрагент по связи)",
    )


class Cpb02Response(BaseModel):
    """Тело ответа эндпоинта CPB.02 в формате, ожидаемом FF Manager."""
    callId: UUID = Field(..., description="Должен совпадать с callId из запроса")
    isCheck: bool = Field(..., description="Прошла ли проверка")
    details: List[Cpb02Detail] = Field(..., description="Детализация проверки")


@router.post("/api/v1/ff/cpb02")
async def cpb02_check(
    body: Cpb02Request,
    docId: Optional[int] = Query(None, description="Идентификатор документа (опционально)"),
):
    """
    CPB.02: для всех контейнеров с внешним взаимодействием в модели заданы TC (компонент capability с code и parents).
    """
    logger.info(
        "CPB.02 — callId=%s productCode=%s docId=%s",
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
        data: Dict[str, Any] = get_workspace_json_cached(docId)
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

    is_check, rows = analyze_cpb02_workspace(data, body.productCode)
    details: List[Cpb02Detail] = [Cpb02Detail(**row) for row in rows]
    return Cpb02Response(callId=body.callId, isCheck=is_check, details=details)
