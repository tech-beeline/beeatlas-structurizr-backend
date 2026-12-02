"""Единый формат пользовательских ошибок эндпоинтов публикации и проверок.

Наружу отдаётся только понятный русский текст в поле ``details``. Причины
внутренних сбоев (стектрейсы, stderr Structurizr CLI, тексты внешних сервисов)
пишутся в лог и в ответ не попадают.
"""

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorDetails(BaseModel):
    """Схема тела ошибки публикации и проверок."""

    details: str

INTERNAL_PUBLISH_ERROR = (
    "Внутренняя ошибка публикации в Structurizr. Обратитесь в поддержку."
)
INTERNAL_CHECKS_ERROR = "Внутренняя ошибка выполнения проверок. Обратитесь в поддержку."
DOCUMENT_SERVICE_UNAVAILABLE = (
    "Сервис документов недоступен. Повторите попытку позже или обратитесь в поддержку."
)
BEEATLAS_UNAVAILABLE = (
    "Сервис BeeAtlas недоступен. Повторите попытку позже или обратитесь в поддержку."
)

# Ошибки, которые архитектор может исправить самостоятельно.
DOCUMENT_NOT_FOUND = (
    "Документ workspace с id {doc_id} не найден. Проверьте идентификатор документа."
)
INVALID_DOCUMENT_JSON = (
    "Не удалось разобрать JSON документа workspace. Проверьте корректность модели."
)
MISSING_CMDB = (
    "В workspace не найден код CMDB. Добавьте в model.properties свойство "
    "workspace_cmdb и повторите публикацию."
)
CMDB_EXTRACTION_FAILED = (
    "Не удалось определить код CMDB в workspace. Проверьте структуру JSON и "
    "свойство workspace_cmdb."
)
PRODUCT_NOT_FOUND = "Продукт с кодом {cmdb} не найден в BeeAtlas. Проверьте код CMDB."
WORKSPACE_NOT_CONFIGURED = (
    "Для продукта {cmdb} не настроен workspace Structurizr (structurizrApiUrl). "
    "Обратитесь к владельцу продукта."
)


class ServiceError(Exception):
    """Ошибка, которую нужно вернуть клиенту как ``{"details": "..."}``."""

    def __init__(self, status_code: int, details: str) -> None:
        self.status_code = status_code
        self.details = details
        super().__init__(details)


async def service_error_handler(request: Request, exc: ServiceError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"details": exc.details})
