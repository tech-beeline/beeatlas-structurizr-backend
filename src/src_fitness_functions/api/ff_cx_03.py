import logging
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from src_fitness_functions.sdk.cx_utils import analyze_cx03

logger = logging.getLogger(__name__)

router = APIRouter(tags=["/api/v1/ff/cx03"])


class Cx03Request(BaseModel):
    """Тело запроса к эндпоинту CX.03."""
    callId: UUID = Field(..., description="UUID вызова от FF Manager")
    productCode: str = Field(..., description="Мнемоника продукта (поле app из run)")


class Cx03Detail(BaseModel):
    """Один элемент в списке деталей (одна строка на найденный CJ)."""
    code: str = Field(..., description="Код объекта проверки (uniqueIdent CJ)")
    name: str = Field(..., description="Наименование")
    status: str = Field(..., description="Статус")
    check: bool = Field(..., description="Результат проверки")
    publicationStatus: str = Field(
        "", description="Статус CJ: «Опубликован» / «Черновик»"
    )
    journeyType: str = Field(
        "", description="Тип CJ: «BPMN» (создан из BPMN) / «BeeAtlas»"
    )


class Cx03Response(BaseModel):
    """Тело ответа эндпоинта CX.03 в формате, ожидаемом FF Manager."""
    callId: UUID = Field(..., description="Должен совпадать с callId из запроса")
    isCheck: bool = Field(..., description="Прошла ли проверка")
    details: List[Cx03Detail] = Field(..., description="Детализация проверки")


@router.post("/api/v1/ff/cx03")
async def cx03_check(
    body: Cx03Request,
    docId: Optional[int] = Query(None, description="Идентификатор документа (опционально)"),
):
    """
    CX.03: наличие у приложения Customer Journey (CJ), построенных на BPMN
    и не являющихся черновиками.

    Проверка идёт по внешним API (не по модели workspace):
    ``/product/api/v1/product/{code}`` — карточка продукта (нужен ``product_id``),
    затем ``/cx/api/cx/v1/product/cj?idProduct={product_id}&sample=ALL`` — CJ продукта.

    Успех — есть хотя бы один CJ с ``bpmn = true`` и ``draft = false``.
    Возвращаются все найденные CJ: по каждому статус (``publicationStatus``:
    «Опубликован»/«Черновик») и тип (``journeyType``: «BPMN»/«BeeAtlas»),
    а ``check`` строки показывает, подходит ли этот CJ.

    ``docId`` принимается для совместимости с контрактом FF, но не используется:
    документ не запрашивается, содержимое workspace проверкой не участвует.
    """
    logger.info(
        "CX.03 — callId=%s productCode=%s docId=%s",
        body.callId,
        body.productCode,
        docId,
    )

    cx_ok, rows = analyze_cx03(body.productCode)
    return Cx03Response(
        callId=body.callId,
        isCheck=cx_ok,
        details=[Cx03Detail(**row) for row in rows],
    )
