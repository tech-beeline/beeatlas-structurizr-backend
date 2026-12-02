# Copyright (c) 2024 PJSC VimpelCom
import os
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import JSONResponse
from json.decoder import JSONDecodeError
from typing import Any, Dict, Optional

from structurizr_utils.models.model_documents import get_document
from structurizr_utils.models.models_product import get_product
from structurizr_utils.utils.utils import get_workspace_cmdb
from structurizr_utils.publishing.assessments import (
    post_assessments_to_sparx,
    post_results_to_ff_manager,
)
from structurizr_utils.publishing.legacy import (
    collect_fitness_statuses,
    publish_architecture_data,
)
from structurizr_utils.publishing.workspace import publish_json_workspace
from . import log_endpoint_call, log_key_milestone, log_error_with_details
from routers.errors import (
    BEEATLAS_UNAVAILABLE,
    CMDB_EXTRACTION_FAILED,
    DOCUMENT_NOT_FOUND,
    DOCUMENT_SERVICE_UNAVAILABLE,
    ErrorDetails,
    INTERNAL_CHECKS_ERROR,
    INTERNAL_PUBLISH_ERROR,
    INVALID_DOCUMENT_JSON,
    MISSING_CMDB,
    PRODUCT_NOT_FOUND,
    WORKSPACE_NOT_CONFIGURED,
    ServiceError,
)
from routers.utils import (
    convert_dsl2json,
    decode_base64,
    SuccessResponse,
)

router = APIRouter()


def _load_document(doc_id: int) -> dict:
    """Загружает документ, возвращая пользователю понятную ошибку."""
    try:
        return get_document(document_id=doc_id)
    except HTTPException as e:
        if e.status_code == 404:
            raise ServiceError(404, DOCUMENT_NOT_FOUND.format(doc_id=doc_id))
        log_error_with_details(e, "document_loading", {"docId": doc_id})
        raise ServiceError(503, DOCUMENT_SERVICE_UNAVAILABLE)
    except JSONDecodeError as e:
        log_error_with_details(e, "document_parsing", {"docId": doc_id})
        raise ServiceError(400, INVALID_DOCUMENT_JSON)
    except Exception as e:
        log_error_with_details(e, "document_loading", {"docId": doc_id})
        raise ServiceError(503, DOCUMENT_SERVICE_UNAVAILABLE)


def _extract_cmdb(data: dict) -> str:
    """Извлекает CMDB-код или объясняет, что именно не так в модели."""
    try:
        cmdb = get_workspace_cmdb(data)
    except Exception as e:
        log_error_with_details(e, "cmdb_extraction", {})
        raise ServiceError(400, CMDB_EXTRACTION_FAILED)
    if cmdb is None or cmdb == "":
        raise ServiceError(400, MISSING_CMDB)
    return cmdb


def _load_product(cmdb: str):
    """Загружает продукт или объясняет, что нужно исправить архитектору."""
    try:
        product = get_product(cmdb)
    except Exception as e:
        log_error_with_details(e, "product_loading", {"cmdb": cmdb})
        raise ServiceError(503, BEEATLAS_UNAVAILABLE)
    if product is None:
        raise ServiceError(404, PRODUCT_NOT_FOUND.format(cmdb=cmdb))
    if product.structurizrApiUrl is None:
        raise ServiceError(404, WORKSPACE_NOT_CONFIGURED.format(cmdb=cmdb))
    return product


# Метода публикации архитектуры в ФДМ
@router.post(
    "/api/v1/workspace/{docId}/fdm",
    response_model=SuccessResponse,
    responses={
        201: {
            "description": "Проверки выполнены успешно",
            "content": {
                "application/json": {
                    "example": {"details": "Ok"}
                }
            }
        },
        400: {
            "description": "Ошибка валидации workspace",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "В workspace не найден код CMDB. Добавьте в model.properties свойство workspace_cmdb и повторите публикацию."}
                }
            }
        },
        404: {
            "description": "Документ или продукт не найден",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "Продукт с кодом PRODUCT_CODE не найден в BeeAtlas. Проверьте код CMDB."}
                }
            }
        },
        503: {
            "description": "Внутренняя ошибка публикации или недоступность внешнего сервиса",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "Сервис документов недоступен. Повторите попытку позже или обратитесь в поддержку."}
                }
            }
        }
    }
)
@log_endpoint_call
def upload_workspace_fdm(docId: int):
    log_key_milestone(f"Loading document id {docId}")
    data = _load_document(docId)

    log_key_milestone("Extracting CMDB code from document")
    cmdb = _extract_cmdb(data)

    log_key_milestone(f"Loading product {cmdb}")
    product_beeatlas = _load_product(cmdb)

    log_key_milestone(f"Starting fitness check for {cmdb}")
    url_sparx = os.getenv("URL_SPARX", None)
    product_id = product_beeatlas.id

    if url_sparx:
        url_sparx = url_sparx.rstrip("/")

    try:
        publish_architecture_data(data=data, cmdb=cmdb, product_id=product_id, url_sparx=url_sparx)
    except Exception as e:
        log_error_with_details(e, "fitness_check_execution", {"cmdb": cmdb, "docId": docId})
        raise ServiceError(503, INTERNAL_PUBLISH_ERROR)

    return JSONResponse(status_code=201, content={"details": "Ok"})


# Отправка DSL в FDM с проверкой локальных фитнес-функций

@router.post(
    "/api/v1/dsl2fdm",
    response_model=Dict,
    responses={
        201: {
            "description": "Проверки выполнены успешно",
            "content": {
                "application/json": {
                    "example": {"details": "Ok"}
                }
            }
        },
        400: {
            "description": "Ошибка валидации workspace",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "В workspace не найден код CMDB. Добавьте в model.properties свойство workspace_cmdb и повторите публикацию."}
                }
            }
        },
        404: {
            "description": "Документ или продукт не найден",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "Продукт с кодом PRODUCT_CODE не найден в BeeAtlas. Проверьте код CMDB."}
                }
            }
        },
        503: {
            "description": "Внутренняя ошибка публикации или недоступность внешнего сервиса",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "Сервис документов недоступен. Повторите попытку позже или обратитесь в поддержку."}
                }
            }
        }
    }
)
@log_endpoint_call
def dsl2fdm(dsl_workspace: Optional[Dict[str, Any]] = Body(default=None)):
    log_key_milestone("Check DSL existance")
    if dsl_workspace is None:
        raise ServiceError(
            400, "Передан пустой запрос. Укажите workspace в кодировке base64."
        )

    log_key_milestone("Check Workspace in DSL")
    if "workspace" not in dsl_workspace or dsl_workspace["workspace"] is None:
        raise ServiceError(
            400, "В запросе отсутствует поле workspace с DSL в кодировке base64."
        )

    log_key_milestone("Check DSL Empty")
    if len(dsl_workspace["workspace"].strip()) == 0:
        raise ServiceError(
            400, "Передан пустой workspace. Укажите DSL в кодировке base64."
        )

    log_key_milestone("Decoding base64 encoded workspace")
    dsl_workspace_decoded = decode_base64(dsl_workspace["workspace"], "utf-8", False)

    if dsl_workspace_decoded is None:
        raise ServiceError(
            400, "Поле workspace должно быть строкой base64 с DSL в кодировке UTF-8."
        )

    try:
        data_result = convert_dsl2json(dsl=dsl_workspace_decoded)
    except Exception as e:
        log_error_with_details(e, "dsl_conversion", {})
        raise ServiceError(503, INTERNAL_PUBLISH_ERROR)

    if data_result.get("errors"):
        log_key_milestone(
            f"DSL conversion failed: {data_result.get('errors')}", level="error"
        )
        raise ServiceError(
            400,
            "Не удалось преобразовать DSL в модель Structurizr. Проверьте синтаксис DSL.",
        )

    data = data_result.get("json")
    log_key_milestone("Extracting CMDB code from document")
    cmdb = _extract_cmdb(data)

    log_key_milestone(f"Loading product {cmdb}")
    product_beeatlas = _load_product(cmdb)

    log_key_milestone(f"Starting fitness check for {cmdb}")
    url_sparx = os.getenv("URL_SPARX", None)
    product_id = product_beeatlas.id

    if url_sparx:
        url_sparx = url_sparx.rstrip("/")

    try:
        publish_architecture_data(data=data, cmdb=cmdb, product_id=product_id, url_sparx=url_sparx)
    except Exception as e:
        log_error_with_details(e, "fitness_check_execution", {"cmdb": cmdb})
        raise ServiceError(503, INTERNAL_PUBLISH_ERROR)

    workspace_id = product_beeatlas.structurizrApiUrl.split('/')[-1]
    log_key_milestone(f"Extracted workspace ID: {workspace_id}")

    try:
        log_key_milestone("Publishing JSON workspace to Structurizr")
        if not publish_json_workspace(cmdb= product_beeatlas.alias,
                               workspace_id=int(workspace_id),
                               structurizrApiKey = product_beeatlas.structurizrApiKey,
                               structurizrApiSecret = product_beeatlas.structurizrApiSecret,
                               product_json=data):
            return JSONResponse(
                status_code=409,
                content={
                    "details": INTERNAL_PUBLISH_ERROR,
                    "workspace_id": workspace_id,
                },
            )

        log_key_milestone("Workspace published successfully")
        return JSONResponse(
            status_code=201,
            content={"details": "Ok", "workspace_id": workspace_id},
        )

    except ServiceError:
        raise
    except Exception as e:
        log_error_with_details(
            e,
            "workspace_publications",
            {"cmdb": cmdb, "workspace_id": workspace_id},
        )
        raise ServiceError(503, INTERNAL_PUBLISH_ERROR)
    

# Проверка fitness-функций для документа
@router.post(
    "/api/v1/fitness-function/local/{docId}",
    response_model=SuccessResponse,
    responses={
        201: {
            "description": "Проверки выполнены успешно",
            "content": {
                "application/json": {
                    "example": {
                        "details": "Ok",
                        "dashboard": "https://dashboard/systems/PRODUCT_CODE"
                    }
                }
            }
        },
        400: {
            "description": "Ошибка валидации workspace",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "В workspace не найден код CMDB. Добавьте в model.properties свойство workspace_cmdb и повторите публикацию."}
                }
            }
        },
        404: {
            "description": "Документ или продукт не найден",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "Продукт с кодом PRODUCT_CODE не найден в BeeAtlas. Проверьте код CMDB."}
                }
            }
        },
        500: {
            "description": "Ошибка сохранения результатов",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "Внутренняя ошибка выполнения проверок. Обратитесь в поддержку."}
                }
            }
        },
        503: {
            "description": "Внутренняя ошибка публикации или недоступность внешнего сервиса",
            "model": ErrorDetails,
            "content": {
                "application/json": {
                    "example": {"details": "Сервис документов недоступен. Повторите попытку позже или обратитесь в поддержку."}
                }
            }
        }
    }
)
@log_endpoint_call
def fitness_check(docId: int,pipelineId : int = 0):

    log_key_milestone(f"Loading document {docId} for process {pipelineId}")
    data = _load_document(docId)

    log_key_milestone("Extracting CMDB code from document")
    cmdb = _extract_cmdb(data)

    log_key_milestone(f"Loading product {cmdb}")
    product_beeatlas = _load_product(cmdb)

    log_key_milestone(f"Starting fitness check for {cmdb}")
    url_sparx = os.getenv("URL_SPARX", None)
    product_id = product_beeatlas.id

    if url_sparx:
        url_sparx = url_sparx.rstrip("/")

    try:
        result = collect_fitness_statuses(
            data=data, cmdb=cmdb, product_id=product_id, include_ea=True
        )
    except Exception as e:
        log_error_with_details(e, "fitness_check_execution", {"cmdb": cmdb, "docId": docId, "pipelineId": pipelineId})
        raise ServiceError(503, INTERNAL_CHECKS_ERROR)

    post_assessments_to_sparx(cmdb=cmdb, result=result, url_sparx=url_sparx)
    post_results_to_ff_manager(cmdb=cmdb, result=result, pipeline_id=pipelineId)

    return JSONResponse(status_code=201, content={"details": "Ok","dashboard":f"https://dashboard/systems/{cmdb}"})