# Structurizr Utils - Вспомогательные утилиты

Данная директория содержит вспомогательные утилиты для работы с Structurizr API и общие функции обработки данных.

## 📁 Структура директории

```
utils/
├── README.md           # Данный файл
├── __init__.py         # Маркер пакета
├── api_loader.py       # Загрузка OpenAPI/proto/WSDL (эндпоинт /api/v1/integration/sla)
├── structurizr.py      # Утилиты для работы с Structurizr API
└── utils.py            # Общие утилиты
```

## 🎯 Обзор модулей

### 1. **structurizr.py** - Structurizr API утилиты
**Назначение**: содержит функции аутентификации и работы с Structurizr On-Premises API.

**Вспомогательные функции:**
- `_number_once()` — nonce: миллисекунды с epoch;
- `_hmac_hex(secret, digest)` — HMAC-SHA256 в hex;
- `_md5(content)` — MD5-хеш содержимого;
- `_base64_str(content)` — base64-кодирование;
- `_message_digest(http_verb, uri_path, definition_md5, content_type, nonce)` —
  сборка digest для заголовка `X-Authorization`.

**Основной класс:**
- `Workspace(id, name, description, apiKey, apiSecret, privateUrl, publicUrl)` —
  представление workspace; метод `print()` пишет поля в лог.

**Функции модуля:**
- `load_workspace(wrk, url_onpremises_base)` — GET workspace по `privateUrl`
  (`dict` или `None`);
- `post_workspace()` — создание workspace по `URL_ONPREMISES_WORKSPACE`;
- `get_workspaces()` — список workspace (при ошибке — `StructurizrException`);
- `get_workspace_cmdb(data)` — CMDB-код и ключи диаграмм из JSON workspace.

**Переменные окружения (читаются при импорте):** `URL_ONPREMISES_BASE`,
`URL_ONPREMISES_WORKSPACE`, `ONPREMISES_PASSWORD`.

### 2. **utils.py** - Общие утилиты
**Назначение**: функции для локальных JSON/DSL-файлов и обработки ошибок.

**Основные функции:**
- `get_workspace_cmdb(data)` — извлечение `workspace_cmdb` из
  `model.properties` (без учёта регистра ключа);
- `load_workspace(json_file_path)` — загрузка JSON workspace из файла;
- `convert_to_json(dsl_file_path, json_file_path)` — конвертация DSL → JSON
  через Structurizr CLI (`/usr/local/structurizr-cli/structurizr.sh`), результат
  в `/tmp/workspace.json`.

**Основной класс:**
- `StructurizrError` — исключение для ошибок чтения/конвертации.

### 3. **api_loader.py** - спецификации API
`ApiLoader` скачивает и разбирает спецификации для эндпоинта
`POST /api/v1/integration/sla`: `download_swagger`, `get_api_methods_rest`,
`get_api_methods_wsdl`, `get_api_methods_proto`, `get_api_methods`.

## 🔧 Использование

### Пример работы с Structurizr API:

```python
from structurizr_utils.utils.structurizr import Workspace, load_workspace

workspace = Workspace(
    id=12345,
    name="My system",
    description="Workspace продукта",
    apiKey="your_api_key",
    apiSecret="your_api_secret",
    privateUrl="/workspace/12345",
    publicUrl="https://structurizr.example.com/share/12345",
)

data = load_workspace(workspace, "https://structurizr.example.com/api")
if data is None:
    print("Не удалось загрузить workspace")
```

### Пример работы с общими утилитами:

```python
from structurizr_utils.utils.utils import (
    load_workspace,
    get_workspace_cmdb,
    StructurizrError,
)

try:
    data = load_workspace("workspace.json")
    cmdb = get_workspace_cmdb(data)
    print(f"CMDB код: {cmdb}")
except StructurizrError as e:
    print(f"Ошибка Structurizr: {e}")
```

### Пример конвертации DSL → JSON:

```python
from structurizr_utils.utils.utils import convert_to_json

json_path = convert_to_json("workspace.dsl", "workspace.json")
print(json_path)  # /tmp/workspace.json
```

## 🔐 Аутентификация

Structurizr On-Premises использует HMAC-SHA256. Для запроса собирается digest:

```python
from structurizr_utils.utils.structurizr import (
    _message_digest, _md5, _hmac_hex, _base64_str, _number_once,
)

nonce = _number_once()
digest = _message_digest(
    http_verb="GET",
    uri_path="/api/workspace/12345",
    definition_md5=_md5(""),
    content_type="",
    nonce=nonce,
)
signature = _base64_str(_hmac_hex("your_api_secret", digest))
headers = {
    "X-Authorization": f"your_api_key:{signature}",
    "Nonce": nonce,
}
```

Для операций создания/списка workspace (`post_workspace`, `get_workspaces`)
используется заголовок `X-Authorization: <ONPREMISES_PASSWORD>`.

## 📊 Статистика модулей

| Модуль | Строк | Назначение |
|--------|-------|------------|
| `structurizr.py` | 132 | HMAC-аутентификация, `Workspace`, загрузка/создание workspace |
| `utils.py` | 109 | CMDB из JSON, чтение файлов, DSL → JSON |
| `api_loader.py` | 176 | Разбор OpenAPI / WSDL / proto |

## 🌐 Интеграции

- **Structurizr On-Premises API** — workspace, share-ссылки, аутентификация.
- **Structurizr CLI** — конвертация DSL → JSON (`convert_to_json`).
- **FDM Gateway / BeeAtlas** — сами утилиты сюда не ходят; клиенты лежат в
  [`models/`](../models/README.md), публикация — в [`publishing/`](../publishing/).

## 🚀 Особенности реализации

### Обработка ошибок
- `load_workspace` при HTTP-ошибке/исключении возвращает `None` и пишет лог;
- `get_workspaces` бросает `StructurizrException`;
- ошибки чтения/конвертации файлов — `StructurizrError`.

### Безопасность
- `requests` вызывается с `verify=False` (корпоративные self-signed сертификаты);
  для продакшена включайте проверку TLS или задавайте `REQUESTS_CA_BUNDLE`.
- HMAC-подпись считается по `apiSecret`; секреты не логируются.

## 📚 Дополнительные ресурсы

- [Structurizr DSL Documentation](https://structurizr.com/dsl)
- [Structurizr On-Premises API](https://structurizr.com/help/api)
- [C4 Model](https://c4model.com/)

### Связанные модули

- [`models/`](../models/README.md) — DTO и клиенты внешних API;
- [`publishing/`](../publishing/) — публикация в BeeAtlas, Sparx, Structurizr.

## 📞 Поддержка

### Известные ограничения
- `convert_to_json` требует установленный Structurizr CLI по фиксированному пути
  `/usr/local/structurizr-cli/structurizr.sh`;
- `Workspace` — простой dataclass-подобный контейнер без сетевых методов:
  запросы выполняют модульные функции.
