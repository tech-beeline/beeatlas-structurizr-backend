import logging
from typing import List
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from src_fitness_functions.beeatlas_api import get_beeatlas_api
from src_fitness_functions.sdk.pg_utils import analyze_pg_product

logger = logging.getLogger(__name__)

router = APIRouter(tags=["/api/v1/ff/pg01"])


class Pg01Request(BaseModel):
    """Тело запроса к эндпоинту PG.01."""

    callId: UUID = Field(..., description="UUID вызова от FF Manager")
    productCode: str = Field(
        ..., description="Мнемоника продукта (поле app из run)"
    )


class Pg01Detail(BaseModel):
    """Технология PostgreSQL либо причина непрохождения проверки."""

    code: str = Field(..., description="Идентификатор технологии или PG.01")
    name: str = Field(..., description="Название технологии или причина")
    status: str = Field(..., description="OK или FAIL")
    check: bool = Field(..., description="Результат по элементу")
    technology: str = Field(
        "", description="Название технологии из карточки продукта"
    )


class Pg01Response(BaseModel):
    """Ответ эндпоинта PG.01 в формате FF Manager (синхронный вызов)."""

    callId: UUID = Field(..., description="Должен совпадать с callId из запроса")
    isCheck: bool = Field(..., description="Прошла ли проверка")
    details: List[Pg01Detail] = Field(..., description="Детализация проверки")


@router.post("/api/v1/ff/pg01")
def pg01_check(body: Pg01Request):
    """
    PG.01: критичность приложения 0–3 и наличие PostgreSQL в технологиях.

    Проверка синхронная и не читает документ workspace: критические данные и
    технологии берутся из карточки продукта BeeAtlas
    (``GET /product/api/v2/product/{code}/info``). Результат возвращается в
    теле HTTP-ответа (``method_synchronous=true`` в FF Manager).
    """
    logger.info(
        "PG.01 — callId=%s productCode=%s",
        body.callId,
        body.productCode,
    )

    product = get_beeatlas_api().fetch_product_info_v2(body.productCode)
    is_check, rows = analyze_pg_product(product, body.productCode)
    return Pg01Response(
        callId=body.callId,
        isCheck=is_check,
        details=[Pg01Detail(**row) for row in rows],
    )
