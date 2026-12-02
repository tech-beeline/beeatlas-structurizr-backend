# REASON Canvas — Structurizr Backend (FastAPI)

## Метаданные

- Название: Structurizr Backend API — управляющий слой архитектурного конвейера VimpelCom (workspace, fitness functions, terraform, интеграции).
- Точка входа: [`src/main.py`](src/main.py), порт `8080`, контейнер собирается из [`Dockerfile`](Dockerfile) (Ubuntu 22.04 + JDK 21 JRE + Python 3.10 + Graphviz + Structurizr CLI `v2025.11.09`).
- Связанные требования: автоматизация цикла `DSL → JSON → Document Service → Structurizr On-Premises → Fitness Functions → Sparx/FF Manager → Terraform/Vega VPS`; экспорт SLA из OpenAPI/WSDL/Proto; HMAC-SHA256 аутентификация для Structurizr On-Premises и FDM Gateway.
- **Структура документа (REASON Canvas):** разделы **R** (Requirements), **E** (Entities), **A** (Approach), **S** (Structure), **O** (Operations), **N** (Norms) и блок **Safeguards** — согласованное описание требований к сервису, контрактов, кода и эксплуатации.


---

## R — Requirements

Ниже перечислены **HTTP-эндпоинты** приложения. Источник истины — `@router.*` декораторы в [`src/routers/`](src/routers/) и подключение пакета [`src/src_fitness_functions/`](src/src_fitness_functions/) в [`src/main.py`](src/main.py). Префикс роутеров не задаётся в `APIRouter()`, все пути прописаны полностью в декораторах. `redirect_slashes` оставлен в значении по умолчанию (FastAPI: `True`), поэтому вариант с trailing slash перенаправляется на канонический путь без него.

### `/api/v1/workspace` — публикация и подготовка модели

| Метод | Путь | Назначение |
|-------|------|------------|
| POST | `/workspace`, `/api/v1/workspace` | Создание нового workspace в Structurizr для продукта BeeAtlas. Тело — `RestProduct` (`code`, `architect_name`). Ответ — `RestWorkspace` (`id`, `code`, `name`, `api_key`, `api_secret`, `api_url`). Конструирует пустой workspace из шаблона `templates/workspace.dsl`, патчит продукт в BeeAtlas. |
| POST | `/api/v1/workspace/validate` | Валидация DSL workspace (`base64` → Structurizr CLI export → JSON). Тело: `{"workspace": "<base64-dsl>"}`. Ответ `200`: `{"valid": "true"}`, ошибка `400` — `{"detail": {"valid": "false", "error": "..."}}`. |
| POST | `/api/v1/workspace/conversion` | Конвертация DSL → JSON без сохранения. Тело аналогично `/validate`. Ответ — workspace JSON в теле. |
| POST | `/api/v1/workspace/conversion2doc` | Конвертация DSL → JSON + сохранение в Document Service. Ответ: `{"doc_id": <int>}`. |
| POST | `/api/v1/workspace/{docId}` | Публикация ранее сохранённого workspace JSON в Structurizr On-Premises. Использует HMAC-SHA256 ключи из BeeAtlas. Ответ `201`: `{"details": "Ok", "workspace_id": "<id>"}`. |
| POST | `/api/v1/workspace/{docId}/fdm` | Публикация архитектурных данных из сохранённого документа (`publish_architecture_data`): capabilities, связи технологий и API — в BeeAtlas и (при заданном `URL_SPARX`) в Sparx EA. Fitness-проверки здесь **не** запускаются, workspace в Structurizr **не** публикуется. Ответ `201`: `{"details": "Ok"}`. |
| POST | `/api/v1/dsl2fdm` | DSL (base64) → JSON, публикация архитектурных данных (`publish_architecture_data`) и публикация JSON workspace в Structurizr On-Premises (`publish_json_workspace`). Ответ `201`: `{"details": "Ok", "workspace_id": "<id>"}`; `409` — workspace не опубликован. |

### `/api/v1/fitness-function` — локальные проверки fitness functions

| Метод | Путь | Назначение |
|-------|------|------------|
| POST | `/api/v1/fitness-function/local/{docId}` | Локальный прогон **агрегированного набора** проверок (compat-шима над `src/src_fitness_functions/sdk/*`, см. [`publishing/legacy.py`](src/structurizr_utils/publishing/legacy.py)) для уже сохранённого документа. Query: `pipelineId` (int, default `0`). При наличии `URL_SPARX` — публикация результатов в Sparx, затем через `FitnessFunctionClient` в FF Manager. Ответ `201`: `{"details": "Ok", "dashboard": "<url>"}`. |

### Формат ошибок публикации и проверок

Для `POST /api/v1/workspace/{docId}`, `POST /api/v1/workspace/{docId}/fdm`, `POST /api/v1/dsl2fdm` и `POST /api/v1/fitness-function/local/{docId}` ошибки `400`, `404`, `409`, `503` возвращаются как `{"details": "<текст на русском>"}` (набор статусов зависит от эндпоинта: `409` — только при неудачной публикации workspace в Structurizr):

- ошибки, которые архитектор может исправить сам (нет `workspace_cmdb`, продукт не найден, невалидный JSON/DSL, не настроен Structurizr workspace), — конкретное указание, что именно не так;
- внутренние ошибки (падение Structurizr CLI, недоступность Structurizr On-Premises, сервиса документов или BeeAtlas) — общий текст без стектрейсов и stderr CLI. Детали пишутся только в лог.

Перечень проверяемых функций (порядок агрегата сохраняется):

| Код | Категория | Реализация |
|-----|-----------|------------|
| `EA.0001` | Соответствие IP-адресации сетевым политикам | [`sdk/ea_utils.py`](src/src_fitness_functions/sdk/ea_utils.py), только в `/api/v1/fitness-function/local/{docId}` |
| `CTX.01-03` | Контекстные диаграммы | [`sdk/context_utils.py`](src/src_fitness_functions/sdk/context_utils.py) |
| `CPB.01-05` | Business / Tech Capability | [`sdk/capability_utils.py`](src/src_fitness_functions/sdk/capability_utils.py) |
| `TECH.01-06` | Соответствие технологий TechRadar | [`sdk/technology_utils.py`](src/src_fitness_functions/sdk/technology_utils.py) |
| `SQ.01-02` | Sequence-диаграммы | [`sdk/sequence_utils.py`](src/src_fitness_functions/sdk/sequence_utils.py) |
| `DEP.01-03` | Diagram размещения | [`sdk/deployment_utils.py`](src/src_fitness_functions/sdk/deployment_utils.py) |
| `CNT.01-03` | Контейнерная модель | [`sdk/container_utils.py`](src/src_fitness_functions/sdk/container_utils.py) |
| `GIT.01` | Git-репозиторий у контейнеров | [`sdk/git_utils.py`](src/src_fitness_functions/sdk/git_utils.py) |
| `ADR.01` | Архитектурные решения | [`sdk/adr_utils.py`](src/src_fitness_functions/sdk/adr_utils.py) |
| `API.01-03` | API / SLA | [`sdk/api_utils.py`](src/src_fitness_functions/sdk/api_utils.py) |

`SEC.01` и `PAT.01` удалены без замены; `CX.01–CX.03`, `DEP.04`, `ADR.02` и `PG.01` доступны только как отдельные эндпоинты `/api/v1/ff/*` и в агрегат не входят.


### `/api/v1/ff` — FF Manager-совместимые эндпоинты (пакет [`src/src_fitness_functions/`](src/src_fitness_functions/))

Общий паттерн: тело с `callId: UUID`, `productCode: str`; для проверок по workspace — query `docId: int`; без `docId` — `501 Not Implemented` (кроме случаев, где явно иначе в коде). Ответы: `isCheck`, `details[]` (см. Pydantic-модели в `src/src_fitness_functions/api/ff_*.py` и раздел **E**).

| Метод | Путь | Назначение |
|-------|------|------------|
| GET | `/health` | Liveness/readiness для группы FF API. Ответ: `{"status": "ok"}`. |
| POST | `/api/v1/ff/adr01` | ADR.01 — в workspace есть ADR (`documentation.decisions`). |
| POST | `/api/v1/ff/adr02` | ADR.02 — LLM-проверка: какие назначенные продукту НФТ реализуют ADR. **Асинхронная внешняя проверка FF Manager**: `202` сразу, результат уходит колбэком в `POST {FF_MANAGER_URL}/api/v1/ff/webhook` (эндпоинт FF Manager, не этого сервиса). В агрегат `/local` не входит. |
| POST | `/api/v1/ff/api01` | API.01 — у приложения есть опубликованные API. |
| POST | `/api/v1/ff/api02` | API.02 — для части методов задан SLA. |
| POST | `/api/v1/ff/api03` | API.03 — для всех TC есть спецификация. |
| POST | `/api/v1/ff/cnt01` | CNT.01 — в модели есть контейнеры системы. |
| POST | `/api/v1/ff/cnt02` | CNT.02 — есть хотя бы одна диаграмма контейнеров. |
| POST | `/api/v1/ff/cnt03` | CNT.03 — вызовы между контейнерами с технологией. |
| POST | `/api/v1/ff/cpb01` | CPB.01 — у продукта есть TC в landscape: карточка продукта по `productCode` → `id` → `GET /capability/api/v1/tech-capabilities/product/{id}`, поле `responsibility`; parents capability-компонентов workspace проверяются как business capability. |
| POST | `/api/v1/ff/cpb02` | CPB.02 — для контейнеров с внешним взаимодействием заданы TC. |
| POST | `/api/v1/ff/cpb03` | CPB.03 — в модели описаны technical capability в Structurizr, их parents — business capability BeeAtlas. |
| POST | `/api/v1/ff/cpb04` | CPB.04 — позиционирование TC (родители без подстрок `dmn.` / `grp.` в коде); в деталях — `rule`, `reason`, `severity`. |
| POST | `/api/v1/ff/cpb05` | CPB.05 — качество описания TC по критерию 101 (PostgreSQL BeeAtlas, `FDMDB_*`); `productCode` → `p.Alias` в SQL. |
| POST | `/api/v1/ff/ctx01` | CTX.01 — есть `systemContextView` для системы с `properties.cmdb` = `productCode`. |
| POST | `/api/v1/ff/ctx02` | CTX.02 — у связей системы на контексте задано `description` (если диаграммы нет — проверка не требуется, `isCheck: true`). |
| POST | `/api/v1/ff/ctx03` | CTX.03 — у связей задана `technology`; в деталях — `target_name` и `technology`. |
| POST | `/api/v1/ff/cx01` | CX.01 — взаимодействие пользователя с системой: Person со связью к SoftwareSystem/Container (по модели). |
| POST | `/api/v1/ff/cx02` | CX.02 — технологии UI: person-related контейнер с технологией из списка UI-label (`cx_utils._FRONTEND_LABELS`). |
| POST | `/api/v1/ff/cx03` | CX.03 — у приложения есть CJ, построенный на BPMN и не являющийся черновиком (Products + CX API). |
| POST | `/api/v1/ff/dep01` | DEP.01 — есть Deployment Environment (`deploymentNodes[].environment`). |
| POST | `/api/v1/ff/dep02` | DEP.02 — есть deployment-диаграмма (`deploymentViews`). |
| POST | `/api/v1/ff/dep03` | DEP.03 — листовые узлы развёртывания сверяются с CMDB через Products API (FDM Gateway). |
| POST | `/api/v1/ff/dep04` | DEP.04 — макросегментация Protected/DMZ и зоны. |
| POST | `/api/v1/ff/ea0001` | EA.0001 — выход в интернет: внешний IP, `external_ip` или host `*.beeline.ru` на deployment-узлах. |
| POST | `/api/v1/ff/git01` | GIT.01 — у контейнеров системы URL git/nexus/harbor (TechRadar — исключение инфраструктурных). |
| POST | `/api/v1/ff/pg01` | PG.01 — критичность приложения 0–3 и наличие PostgreSQL в технологиях продукта. **Синхронная**, без `docId` (`method_synchronous=true`). |
| POST | `/api/v1/ff/sq01` | SQ.01 — у каждой TC из каталога продукта (Capability API, `responsibility`) есть `dynamicView`. |
| POST | `/api/v1/ff/sq02` | SQ.02 — на sequence TC все связи с HTTP-методом в `description` (без фильтра по технологии). |
| POST | `/api/v1/ff/tech01` | TECH.01 — технологии продукта в TechRadar. |
| POST | `/api/v1/ff/tech02` | TECH.02 — нет технологий в статусе HOLD. |
| POST | `/api/v1/ff/tech03` | TECH.03 — у контейнеров заданы технологии. |
| POST | `/api/v1/ff/tech04` | TECH.04 — нет протоколов в статусе hold. |
| POST | `/api/v1/ff/tech05` | TECH.05 — протоколы взаимодействий из TechRadar. |
| POST | `/api/v1/ff/tech06` | TECH.06 — технологии из мониторинга/Git в архитектуре. |

Реализация: [`src/main.py`](src/main.py) подключает роутеры из [`src/src_fitness_functions/api/`](src/src_fitness_functions/api/); для CPB — разбор workspace и вызовы внешних API только через [`beeatlas_api.py`](src/src_fitness_functions/beeatlas_api.py) и БД в [`sdk/capability_utils.py`](src/src_fitness_functions/sdk/capability_utils.py) (без импорта `structurizr_utils` в CPB-слое).

### `/api/v1/workspace/.../terraform` — генерация Terraform

| Метод | Путь | Назначение |
|-------|------|------------|
| GET | `/api/v1/workspace/{docId}/terraform` | Генерация Terraform HCL из сохранённого документа. Query: `token` (Vega VPS JWT), `environment`. Ответ — `text/plain` HCL. |
| POST | `/api/v1/workspace/terraform/generate` | Генерация Terraform HCL из переданного workspace JSON (raw body). Header `X-Token` — Vega VPS JWT. Query: `environment`. |

Поддерживаемые типы ресурсов: `Vm` → `vega_server`, `PostgreSQL` → `vega_postgresql`, `MongoDB` → `vega_mongodb`, `Redis` → `vega_redis`, `KafkaCluster` → `vega_kafka_cluster` + `vega_kafka_topic` (см. [`model_terraform.py`](src/structurizr_utils/models/model_terraform.py), шаблон [`templates/terraform/main.jinja`](templates/terraform/main.jinja)).

### `/api/v1/integration` — расчёт SLA

| Метод | Путь | Назначение |
|-------|------|------------|
| POST | `/api/v1/integration/sla` | Расчёт SLA из спецификации API. Тело — raw text (`OpenAPI/Swagger`, `WSDL`, `Protocol Buffers`). Ответ — `text/plain` со строками вида `"GET /api/users" rps=25;latency=150;error_rate=0.1`. В текущей реализации значения генерируются случайно (`get_sla_from_parser` в [`routers/integraion.py`](src/routers/integraion.py)); закомментированный код заготовлен под LLM (RuadaptQwen / DeepSeek). |

### Служебные эндпоинты

| Метод | Путь | Назначение |
|-------|------|------------|
| GET | `/actuator/prometheus` | Метрики Prometheus в текстовом формате (`http_requests_total`, `http_request_duration_seconds`). Запросы к этому пути не учитываются в счётчиках — исключаются в middleware и в `uvicorn.access` логе. |
| GET | `/docs`, `/redoc`, `/openapi.json` | OpenAPI документация (FastAPI). Кастомизация заголовка/версии в [`custom_openapi`](src/main.py). |

**Общие нефункциональные ожидания к API:**

- OpenAPI/Swagger UI (`/docs`, `/redoc`) — включены автоматически FastAPI.
- Валидация тел — Pydantic v2 (см. [`requirements/base.txt`](requirements/base.txt)).
- Сбор метрик HTTP — middleware с Prometheus `Counter`/`Histogram` в [`src/main.py`](src/main.py).
- Глобальный обработчик `RequestValidationError` → `400 {"detail": "Some of parameters is empty or missing"}`.
- Для долгих операций (Structurizr CLI export/push, `check-ai`, генерация Terraform) ограничения по таймауту в коде не выставлены; контейнер запускается без явного worker-таймаута uvicorn — учитывать при балансировке/ингрессе.

---

## E — Entities

Источник полей — Pydantic-модели в [`src/structurizr_utils/models/`](src/structurizr_utils/models/) и [`src/src_fitness_functions/`](src/src_fitness_functions/). База данных не используется: модели — это **DTO/контракты** для REST-вызовов внешних систем и тел эндпоинтов.

### Core REST DTO (запросы/ответы Structurizr Backend)

#### `RestProduct` ([`models_workspace.py`](src/structurizr_utils/models/models_workspace.py))

| Поле | Тип | Описание |
|------|-----|----------|
| code | str | CMDB-код продукта в BeeAtlas |
| architect_name | str | Имя архитектора (для шаблона workspace) |

#### `RestWorkspace` ([`models_workspace.py`](src/structurizr_utils/models/models_workspace.py))

| Поле | Тип | Описание |
|------|-----|----------|
| id | int | ID workspace в Structurizr On-Premises |
| code | str | CMDB-код продукта |
| name | str | Имя workspace |
| api_key | str | API-ключ Structurizr (HMAC) |
| api_secret | str | API-секрет Structurizr (HMAC) |
| api_url | str | Публичный URL workspace |

#### `DSLWorkspace` ([`routers/utils.py`](src/routers/utils.py))

`TypedDict { workspace: str }` — DSL workspace в виде base64-строки UTF-8.

#### `SuccessResponse` ([`routers/utils.py`](src/routers/utils.py))

| Поле | Тип | Описание |
|------|-----|----------|
| details | str | Текстовая метка результата (`"Ok"`) |
| workspace_id | str, optional | ID опубликованного workspace |
| dashboard | str, optional | Ссылка на dashboard FF Manager |

#### `Adr01Request` / `Adr01Response` / `AdrDetail` ([`src/src_fitness_functions/api/ff_adr_01.py`](src/src_fitness_functions/api/ff_adr_01.py))

Адаптер для FF Manager. `Adr01Request` содержит `callId: UUID`, `productCode: str`. Ответ — список `AdrDetail` (`code`, `name`, `status`, `check`).

#### ADR.02 ([`src/src_fitness_functions/api/ff_adr_02.py`](src/src_fitness_functions/api/ff_adr_02.py))

`Adr02Request` — `callId: UUID`, `productCode: str`, опционально `branch`; query `docId`. Проверка работает по правилу FF Manager для **асинхронных внешних проверок** (`method_synchronous=false`): эндпоинт проверяет `docId` и конфигурацию LLM/FF Manager, сразу возвращает `202 {"callId", "status": "accepted"}`, а анализ выполняет в фоне.

В фоне для каждого ADR из `documentation.decisions` выполняется **один** запрос к корпоративной LLM (параллельно, с ограничением `ADR02_CONCURRENCY`): в промпт передаются ADR (`code`, `name`, `content`) и все **назначенные продукту** НФТ с паттернами (`GET /product/api/v1/nfr/product?alias={productCode}`). Результат отправляется колбэком `POST {FF_MANAGER_URL}/api/v1/ff/webhook` с тем же `callId`:

- `isCheck: true` — только если найдена **хотя бы одна** пара ADR–НФТ; `details[]` — только реализованные пары (`adr_code`, `adr_name`, `nfr_code`, `nfr_name`, `check: "True"`, `implementation`), `countDetail`/`successDetail`;
- `isCheck: false` — если ни одной пары не найдено, а также если ADR или назначенных НФТ нет вообще; `details: []`;
- ошибка взаимодействия с LLM хотя бы по одному ADR — `isCheck: false`, `details` = `Ошибка взаимодействия с LLM: <причина>. Не удалось проверить ADR: …`.

Если LLM или URL FF Manager не настроены, первый POST сразу возвращает `503 {"details": "Ошибка взаимодействия с LLM…"}`/`{"details": "Ошибка взаимодействия с FF Manager…"}`. Логика — [`sdk/adr_nfr_utils.py`](src/src_fitness_functions/sdk/adr_nfr_utils.py), LLM-клиент — [`sdk/llm_client.py`](src/src_fitness_functions/sdk/llm_client.py), webhook — [`sdk/ff_manager_client.py`](src/src_fitness_functions/sdk/ff_manager_client.py). Эндпоинт доступен только для явного запуска и **не входит** в `collect_fitness_statuses`, `/local`, `/fdm`, `/dsl2fdm`.

#### CTX.01–CTX.03 ([`src/src_fitness_functions/api/ff_ctx_01.py`](src/src_fitness_functions/api/ff_ctx_01.py) … [`ff_ctx_03.py`](src/src_fitness_functions/api/ff_ctx_03.py))

Контракт как у ADR/CNT: `callId`, `productCode`, `docId`. Детали — `code`, `name`, `status`, `check`. Разбор workspace — [`sdk/context_utils.py`](src/src_fitness_functions/sdk/context_utils.py) (без `structurizr_utils`). **CTX.01** — по одной строке на каждый `systemContextView` (`code` = `key` диаграммы). **CTX.02** / **CTX.03** — по каждой связи целевой системы на контекстной диаграмме: сначала строки с `check: true` (есть `description` / `technology`), затем с `check: false`; у **CTX.03** в деталях — `target_name` и `technology` (найденное значение из связи). При отсутствии контекстной диаграммы CTX.02/03 возвращают одну сводную строку `check: true` (связи не анализируются, как в `check_context`).

#### CX.01–CX.03 ([`src/src_fitness_functions/api/ff_cx_01.py`](src/src_fitness_functions/api/ff_cx_01.py) … [`ff_cx_03.py`](src/src_fitness_functions/api/ff_cx_03.py))

Контракт как у ADR/CTX: `callId`, `productCode`, `docId`. **CX.01 и CX.02** проводятся **по модели** (`model.people`, `model.softwareSystems[].containers[]`), без анализа View. Разбор workspace — [`sdk/cx_utils.py`](src/src_fitness_functions/sdk/cx_utils.py). «Признак UI» у Person — любая relationship к целевой SoftwareSystem или её контейнеру (в любом направлении: person→system/container, system→person, container→person). **CX.01** — по одной строке на каждый UI-Person (`code` = id Person). **CX.02** — по одному контейнеру, связанному с Person, у которого `technology` содержит label из фиксированного списка UI-технологий `_FRONTEND_LABELS` (источник — export_technology xlsx: React, Angular, Vue, Next.js, HTML, CSS, JavaScript, TypeScript и др.); в деталях дополнительно поле `technology`. Если person-related контейнеров нет, CX.02 возвращает одну сводную строку `check: true` «проверка не требовалась»; если система не найдена по `productCode` — FAIL-строка «Система не найдена по productCode». **CX.03** — у приложения есть Customer Journey, построенный на BPMN и не являющийся черновиком; выполняется **по внешним API**, модель workspace не используется: `BeeAtlasAPI.fetch_product_by_code` (`GET /product/api/v1/product/{code}` → `id`) и `BeeAtlasAPI.fetch_product_cj` (`GET /cx/api/cx/v1/product/cj?idProduct={id}&sample=ALL`). Успех — хотя бы один CJ с `bpmn = true` и `draft = false`; в `details` попадают **все** найденные CJ (`code` = `uniqueIdent`), у каждого `publicationStatus` («Опубликован»/«Черновик» по `draft`), `journeyType` («BPMN»/«BeeAtlas» по `bpmn`) и `check` строки — подходит ли этот CJ. `docId` принимается для совместимости с контрактом FF, но не используется (501/404 по документу нет).

#### DEP.01–DEP.03 ([`src/src_fitness_functions/api/ff_dep_01.py`](src/src_fitness_functions/api/ff_dep_01.py) … [`ff_dep_03.py`](src/src_fitness_functions/api/ff_dep_03.py))

Контракт как у ADR/CTX: `callId`, `productCode`, `docId`. Разбор workspace — [`sdk/deployment_utils.py`](src/src_fitness_functions/sdk/deployment_utils.py) (без `structurizr_utils`). **DEP.01** — по одной строке на каждый уникальный `deploymentEnvironment` среди корневых `deploymentNodes` (`code` и `name` = значение `environment`). **DEP.02** — по каждой `deploymentView` (`code` = `key`, `name` = `title`). **DEP.03** — сверка листовых VM-узлов (`properties.host`/`name`) с CMDB через Products API (`BeeAtlasAPI.fetch_product_infra_parents`, FDM Gateway); потомки узлов с `properties.type`, содержащим `k8s`/`vm`, не проверяются; в `details` сначала строки `check: true`, затем `check: false`; если узлов для сверки нет — одна строка `DEP.03` FAIL. DEP.04 — заглушка.

#### EA.0001 ([`src/src_fitness_functions/api/ff_ea_0001.py`](src/src_fitness_functions/api/ff_ea_0001.py))

Контракт как у ADR: `callId`, `productCode`, `docId`. Разбор workspace — [`sdk/ea_utils.py`](src/src_fitness_functions/sdk/ea_utils.py). Обход поддерева каждого корневого `deploymentEnvironment`: внешний IP в `properties.ip`, `properties.external_ip` или host `*.beeline.ru`. В `details` — **по одной строке на каждый уникальный environment** (`code` = environment, `status`/`check`: `OK`/`true` при выходе в интернет на стенде, иначе `FAIL`/`false`); сначала стенды с выходом, затем без. `isCheck: true`, если хотя бы на одном стенде есть признак выхода в интернет.

#### TECH.01–TECH.06 ([`src/src_fitness_functions/api/ff_tech_01.py`](src/src_fitness_functions/api/ff_tech_01.py) … [`ff_tech_06.py`](src/src_fitness_functions/api/ff_tech_06.py))

Контракт как у ADR: `callId`, `productCode`, `docId`. TechRadar — [`techradar_cache.py`](src/src_fitness_functions/api/techradar_cache.py) (read-through, TTL 15 мин) и [`beeatlas_api.py`](src/src_fitness_functions/beeatlas_api.py); разбор workspace — [`sdk/technology_utils.py`](src/src_fitness_functions/sdk/technology_utils.py). **TECH.01** — технологии контейнеров (не `source=landscape`) в TechRadar. **TECH.02** — нет HOLD у технологий контейнеров. **TECH.03** — у контейнеров задано `technology`. **TECH.04** — нет HOLD у протоколов связей контейнеров. **TECH.05** — протоколы связей из TechRadar. **TECH.06** — технологии мониторинга (`product-tech`) есть в архитектуре. При недоступном TechRadar — `status: SKIP`. В `details` сначала `check: true`, затем `check: false` (где применимо).

#### GIT.01 ([`src/src_fitness_functions/api/ff_git_01.py`](src/src_fitness_functions/api/ff_git_01.py))

Контракт как у ADR: `callId`, `productCode`, `docId`. Разбор — [`sdk/git_utils.py`](src/src_fitness_functions/sdk/git_utils.py). По каждому контейнеру целевой системы (не `external`, не инфраструктурный по TechRadar): `code` = id контейнера, `name` = имя сервиса (контейнера), `git` = URL репозитория (`git` / `nexus` / `harbor`); в `details` сначала `check: true`, затем `check: false`. TechRadar — `BeeAtlasAPI.fetch_techradar_infrastructure_labels` (`URL_TECHRADAR`).

#### PG.01 ([`src/src_fitness_functions/api/ff_pg_01.py`](src/src_fitness_functions/api/ff_pg_01.py))

**Синхронная** проверка (`def`, результат в теле ответа, `docId` не нужен): данные берутся из карточки продукта BeeAtlas `GET /product/api/v2/product/{productCode}/info` (`fetch_product_info_v2`) — поле `critical` должно быть в диапазоне 0–3 (`CL_0`…`BO_3` / `0-Core`…`3-Business Operation`), а среди `techProducts[].tech.label` должна быть хотя бы одна технология, содержащая `postgresql` без учёта регистра. При успехе `isCheck: true`, `details[]` — только технологии PostgreSQL (`code` = id технологии, `name`/`technology` = label, `status: OK`, `check: true`). Иначе `isCheck: false` и одна строка с причиной (`code: PG.01`, `status: FAIL`). Логика — [`sdk/pg_utils.py`](src/src_fitness_functions/sdk/pg_utils.py).

#### SQ.01–SQ.02 ([`src/src_fitness_functions/api/ff_sq_01.py`](src/src_fitness_functions/api/ff_sq_01.py), [`ff_sq_02.py`](src/src_fitness_functions/api/ff_sq_02.py))

Контракт как у ADR. **Каталог TC** загружается из Capability API: `GET /product/api/v1/product/{productCode}` (числовой `id`) → `GET /capability/api/v1/tech-capabilities/product/{id}`, поле `responsibility`. Привязка TC к контейнерам (интерфейсы/операции Products API) **не используется**. **SQ.01** — у каждой TC каталога должен быть `dynamicView`; `code` в деталях — ровно тот код, который вернул API. `key` диаграммы может совпадать с этим кодом или быть без префикса продукта (`MOBILEAPP.0013` ↔ `0013`); добавлять префикс к коду API, в котором его нет, нельзя. В деталях сначала найденные диаграммы (`name` — имя диаграммы, `status: OK`, `check: true`, `plantUML`), затем TC без диаграмм (`code`, `status: FAIL`, `check: false`). Если каталог пуст или недоступен — одна строка FAIL. **SQ.02** — `key` dynamicView сопоставляется с TC каталога по тем же правилам (точный код API или без префикса продукта); по каждой связи (без фильтра по технологии) в `description` **самого dynamicView** (конкретное применение связи, не общее описание из модели C4) должен быть HTTP-метод (`GET`/`POST`/…). В `details[]`: `code` — код TC из API, `step` — номер шага (по `order`, иначе позиция), `call` — распознанный вызов `МЕТОД ПУТЬ`, `caller_cmdb` / `callee_cmdb` — CMDB вызывающего и вызываемого продукта, `check` — результат по вызову; дополнительно сохраняются `name` (описание связи с dynamicView как есть, без префиксов/суффиксов) и `status`. Сначала корректные вызовы, затем ошибки. Если для dynamicView в каталоге нет TC, добавляется успешная строка (`code: ""`, `step: 0`, пустые `call`/`caller_cmdb`/`callee_cmdb`, `name` — `Отсутствует TC для dynamicView с кодом "<key>" и именем "<title>"`); на `isCheck` она не влияет. Если в каталоге нет TC — одна строка `check: true`; если dynamicViews вообще нет — сводная строка `check: true`; если у сопоставленных диаграмм нет вызовов — сводная строка `check: true`. Логика — [`sdk/sequence_utils.py`](src/src_fitness_functions/sdk/sequence_utils.py).

#### CPB.01–CPB.05 ([`src/src_fitness_functions/api/ff_cpb_01.py`](src/src_fitness_functions/api/ff_cpb_01.py) … [`ff_cpb_05.py`](src/src_fitness_functions/api/ff_cpb_05.py))

Тот же контракт, что у ADR.01: тело с `callId`, `productCode`, query `docId` (без `docId` — `501`). Ответы: `Cpb0xResponse` со списком деталей; для **CPB.01** элементы `Cpb01Detail` — поля `code`, `name`, `source` (`Landscape`, `Structurizr` или `FAIL`), `parents`, `check`. Перечень и коды берутся только из `responsibility` Capability API; capability-компоненты Structurizr не добавляются в успешный перечень. `product_id` определяется по `productCode` через карточку продукта, переменная окружения для него не нужна. Дополнительно, если в workspace есть полные capability-компоненты (`type=capability`, непустые `code` и `parents`), их `parents` из `properties` проверяются по каталогу business capability BeeAtlas: отсутствующий parent или parent, являющийся technical capability, даёт FAIL-строку с кодом `{productCode}.{code}`, `source: "Structurizr"`, `check: false` и причиной в `name`; `isCheck` становится `false`. Валидные workspace-компоненты отдельными OK-строками не добавляются. Поле `parents` в Pydantic-модели объявлено как `str`: наружу уходит строковое представление списка родительских возможностей (например, `"[{'code': 'BC.001'}]"`), а не массив объектов. Для **CPB.02** дополнительно `container_name`, `technical_capability`, `external_callers` — тоже строки (строковое представление списков полных кодов TC и внешних участников); в `details` — **по каждой внешней связи** контейнера: сначала строки с полной TC (`check: true`, `status: OK`), затем связи без полной TC (`check: false`, `status: FAIL`); если контейнеров с внешним взаимодействием нет — одна сводная строка. Для **CPB.03** формат как у **CPB.01** (`code`, `name`, `source`, `parents` как строка, `check`): сначала полные TC (`code` + `parents`; `check: true` при валидных parents, иначе `check: false` с причиной в `name`), затем неполные компоненты `type=capability` без `code` и/или `parents` (`check: false`). Parents каждой полной TC проверяются по каталогу business capability BeeAtlas (`GET /capability/api/v1/business-capability?findBy=ALL`): отсутствующий parent или parent, являющийся technical capability продукта либо capability-компонента workspace, даёт `check: false` с причиной в `name`; при недоступности каталога — `check: false`. `isCheck` — есть ли хотя бы одна полная TC и валидны ли parents у всех полных TC. Для **CPB.04** — `code`, `name`, `status`, `check`, а также `rule` (например `CPB.04`, `CPB.04_PARENT_DMN`, `CPB.04_PARENT_GRP` или комбинация через `+`), `reason`, `severity` (`ok` / `error`). Для **CPB.05** — `code`, `name`, `status`, `check`; при неполных или пустых `FDMDB_*` запрос к PostgreSQL не выполняется — в `details` одна строка со `status: SKIP`, `check: true` и пояснением в `name` (список отсутствующих переменных). Разбор workspace, HTTP к Document Service / Capability и внешние переменные — в [`src/src_fitness_functions/sdk/capability_utils.py`](src/src_fitness_functions/sdk/capability_utils.py) и [`beeatlas_api.py`](src/src_fitness_functions/beeatlas_api.py) (без импортов `structurizr_utils`). Дополнительно: `CAPABILITY_API_URL` (по умолчанию как в `CapabilityClient`); `FDMDB_SERVER`, `FDMDB_DB`, `FDMDB_USERNAME`, `FDMDB_PASS` — для CPB.05.

### Доменные модели BeeAtlas (`models_product.py`)

Полный список (более 60 классов) — в [`src/structurizr_utils/models/models_product.py`](src/structurizr_utils/models/models_product.py). Ключевые:

| Модель | Назначение |
|--------|------------|
| `Product` | Продукт BeeAtlas: `id`, `alias`, `name`, `gitUrl`, `structurizrApi{Key,Secret,Url,WorkspaceName}`, `techProducts[]`, `discoveredInterfaces[]`. |
| `TechProduct`, `TechDTO`, `ProductTechRelationDTO` | Связь продукта с технологиями TechRadar. |
| `DiscoveredInterface`, `DiscoveredOperation`, `DiscoveredParameter` | Обнаруженные API-интерфейсы продукта. |
| `Interface`, `ContainerDTO`, `ProductInterfaceDTO`, `MapicInterfaceDTO` | Связи на уровне контейнеров и MAPIC. |
| `FitnessFunctionDTO`, `FitnessFunctionResponseDTO`, `AssessmentResponseDTO` | Контракты публикации результатов в FF Manager (`FitnessFunctionClient`). |
| `FitnessFunctionClient` | HTTP-клиент к FF Manager (через FDM Gateway). |

### Модели Terraform (`model_terraform.py`)

| Модель | Vega-провайдер |
|--------|----------------|
| `Vm` | `vega_server` |
| `PostgreSQL` | `vega_postgresql` |
| `MongoDB` | `vega_mongodb` |
| `Redis` | `vega_redis` |
| `KafkaCluster` | `vega_kafka_cluster` + `vega_kafka_topic` |
| `GeneralResource` | дженерик для остальных типов |
| `Resources` | контейнер: `List[Union[Vm, PostgreSQL, MongoDB, Redis, KafkaCluster, GeneralResource]]` |

### Клиенты внешних систем

| Клиент | Файл | Назначение |
|--------|------|------------|
| `VegaVPSClient` | [`model_vega_vps.py`](src/structurizr_utils/models/model_vega_vps.py) | Vega VPS API (`get_flavors`, `get_images`, `get_regions`); DTO серверов, томов, квот. |
| `CapabilityClient` | [`model_capability.py`](src/structurizr_utils/models/model_capability.py) | Business / Tech Capability API. |
| `SystemServiceClient` | [`model_system_service.py`](src/structurizr_utils/models/model_system_service.py) | SystemService (методы, SLA, мониторинг). |
| `DocumentService` | [`model_documents.py`](src/structurizr_utils/models/model_documents.py) | Document Service (`upload_workspace_json`, `get_document`). |
| `FitnessFunctionClient` | [`models_product.py`](src/structurizr_utils/models/models_product.py) | Публикация результатов fitness functions в FF Manager / FDM Gateway. |
| `HTTPClient` + `HMACAuth/JWTAuth/NoAuth` | [`src/src_fitness_functions/sdk/`](src/src_fitness_functions/sdk/) | Унифицированный SDK для вызовов FDM Gateway (retries, HMAC-SHA256, типизированные исключения). |

### Конфигурация (`Settings`)

[`src/src_fitness_functions/config.py`](src/src_fitness_functions/config.py) — `pydantic_settings.BaseSettings`:

| Поле | Env-переменная | Назначение |
|------|----------------|------------|
| gateway_url | `GATEWAY_URL` | Базовый URL FDM Gateway для SDK. |
| api_key | `API_KEY` | API-ключ FDM Gateway (HMAC). |
| api_secret | `API_SECRET` | API-секрет FDM Gateway (HMAC). |
| llm_api_url | `LLM_API_URL` | База OpenAI-совместимой LLM. |
| llm_model | `LLM_MODEL` | Модель (`Qwen3.8-27B`). |
| llm_api_key | `LLM_API_KEY` | Bearer-токен LLM (Vault). |
| llm_timeout_seconds | `LLM_TIMEOUT_SECONDS` | Таймаут запроса LLM (300). |
| llm_max_tokens | `LLM_MAX_TOKENS` | Максимум токенов ответа. |
| llm_temperature | `LLM_TEMPERATURE` | Температура. |
| llm_retry_count | `LLM_RETRY_COUNT` | Ретраи 429/5xx. |
| llm_verify_ssl | `LLM_VERIFY_SSL` | Проверка TLS (по умолчанию false). |
| llm_enable_thinking | `LLM_ENABLE_THINKING` | `chat_template_kwargs.enable_thinking`. |
| adr02_max_adrs | `ADR02_MAX_ADRS` | Максимум ADR на один вызов ADR.02. |
| adr02_concurrency | `ADR02_CONCURRENCY` | Сколько ADR опрашивать у LLM параллельно (по умолчанию 5). |
| ff_manager_url | `FF_MANAGER_URL` / `INTEGRATION_FF_MANAGER_URL` | Базовый URL FF Manager для webhook ADR.02. |

Загружается из `.env`/`.env_dev` в корне репозитория (`extra="ignore"` — посторонние переменные не ломают валидацию). Прочие URL читаются напрямую через `os.getenv(...)` в [`src/structurizr.py`](src/structurizr.py), [`src/routers/terraform.py`](src/routers/terraform.py), интеграционных клиентах. Для эндпоинтов CPB в `src_fitness_functions` дополнительно: `CAPABILITY_API_URL`, `FDMDB_SERVER`, `FDMDB_DB`, `FDMDB_USERNAME`, `FDMDB_PASS` — для CPB.05 все четыре `FDMDB_*` должны быть **непустыми**; перед запросом к БД подгружаются незаданные в процессе ключи из `.env`/`.env_dev` (если установлен `python-dotenv`, см. [`capability_utils.py`](src/src_fitness_functions/sdk/capability_utils.py)).

### Диаграмма потока публикации (DSL → FDM)

```mermaid
sequenceDiagram
    participant C as Клиент (CI/UI)
    participant API as Structurizr Backend
    participant CLI as Structurizr CLI
    participant STR as Structurizr On-Prem
    participant DOC as Document Service
    participant BEE as BeeAtlas
    participant SPX as Sparx EA
    participant FFM as FF Manager

    C->>API: POST /api/v1/workspace/conversion2doc (base64 DSL)
    API->>CLI: export DSL → JSON
    CLI-->>API: workspace.json
    API->>DOC: upload workspace.json
    DOC-->>API: doc_id

    C->>API: POST /api/v1/fitness-function/local/{docId}
    API->>DOC: get_document(docId)
    DOC-->>API: workspace JSON
    API->>BEE: get_product(cmdb)
    BEE-->>API: Product
    API->>API: collect_fitness_statuses (sdk/*_utils, по цепочке)
    par результаты
        API->>SPX: POST /api/v4/systems/{cmdb}/assessments (если URL_SPARX)
        API->>FFM: FitnessFunctionClient.post_fitness_functions
    end
    API-->>C: {"details": "Ok", "dashboard": "..."}
```

---

## A — Approach

- **Один FastAPI-процесс**, роутеры группируются по доменам (`workspace`, `fitness_functions`, `terraform`, `integraion`). Дополнительный пакет [`src/src_fitness_functions/`](src/src_fitness_functions/) предоставляет HTTP-эндпоинты, совместимые с FF Manager, и единый SDK (`HTTPClient` + `HMACAuth`) для походов в FDM Gateway. Пакет подключается в `src/main.py`: в `sys.path` добавляются и корень репозитория, и `src/` — оба пути живут в одной точке входа и одном `OpenAPI`.
- **Хранение состояния отсутствует**: backend stateless. Источник истины по продуктам — BeeAtlas, по архитектурным документам — Document Service, по моделям — Structurizr On-Premises. Локально создаются только временные файлы DSL/JSON в `tempfile.gettempdir()` (с удалением после публикации).
- **Структурный путь конвертации** идёт через **Structurizr CLI** (`/usr/local/structurizr-cli/structurizr.sh export/push`) — внутрь образа кладётся официальный CLI `v2025.11.09` (см. [`Dockerfile`](Dockerfile)). Это снимает необходимость воспроизводить парсер DSL на Python.
- **Аутентификация во внешние системы**: HMAC-SHA256 (Structurizr On-Premises — [`src/structurizr.py`](src/structurizr.py); FDM Gateway — [`src/src_fitness_functions/sdk/auth.py`](src/src_fitness_functions/sdk/auth.py)); JWT (Vega VPS, токен в `Header` или query); пароль (legacy `ONPREMISES_PASSWORD`). Чувствительные значения — только в `.env`/секретах CI, не в коде.
- **Fitness functions** — две поверхности: (1) агрегированный compat-прогон в [`routers/fitness_functions.py`](src/routers/fitness_functions.py) поверх [`publishing/legacy.py`](src/structurizr_utils/publishing/legacy.py) — анализаторы из [`src/src_fitness_functions/sdk/`](src/src_fitness_functions/sdk/), каждый вызов изолирован (`_safe`, исключения не пробрасываются наружу); (2) отдельные HTTP-адаптеры под FF Manager в [`src/src_fitness_functions/api/`](src/src_fitness_functions/api/) (`ff_*`), без импорта `structurizr_utils` в CPB-слое — логика workspace/Capability API/БД в [`sdk/capability_utils.py`](src/src_fitness_functions/sdk/capability_utils.py). Записи во внешние системы вынесены в [`publishing/`](src/structurizr_utils/publishing/). **Исходящий HTTP** к Document Service, Capability backend и произвольным URL спецификаций (OpenAPI и т.д.) внутри `src_fitness_functions` централизован в [`beeatlas_api.py`](src/src_fitness_functions/beeatlas_api.py) — см. норму в разделе **N**. Это позволяет вызывать проверки по одной из FF Manager и при этом сохранить прежний локальный «комбайн» `/api/v1/fitness-function/local/{docId}`.
- **Шаблонизация инфраструктуры** — Jinja2 (`templates/workspace.dsl`, `templates/terraform/main.jinja`). Изменения в DSL/HCL — через шаблоны, не через конкатенацию строк.
- **Метрики и логи**: Prometheus middleware считает `http_requests_total` и `http_request_duration_seconds` на каждый запрос (исключая `/actuator/prometheus`); логи структурированы через декораторы в [`src/routers/__init__.py`](src/routers/__init__.py) (`log_endpoint_call`, `log_key_milestone`, `log_error_with_details`, `log_function_entry/exit`).

---

## S — Structure

Корень репозитория **`structurizr-backend/`**:

| Путь | Назначение |
|------|------------|
| [`Dockerfile`](Dockerfile) | Production-образ: Ubuntu 22.04 + JDK 21 JRE + Python 3.10 + Graphviz + Structurizr CLI `v2025.11.09`. `CMD ["python3", "/opt/structurizr_backend/src/main.py"]`. |
| [`docker-compose.yml`](docker-compose.yml) | Поднимает контейнер `structurizr_backend` с пробросом `8080:8080`, монтированием рабочей копии, сборкой из [`Dockerfile`](Dockerfile) и `env_file: ".env_dev"`. |
| [`requirements/base.txt`](requirements/base.txt) | Python-зависимости (FastAPI 0.133, Uvicorn 0.35, Pydantic 2.12 + pydantic-settings 2.10, requests 2.32, httpx 0.28, Jinja2 3.1, PyYAML 6.0, zeep 4.2, psycopg2-binary 2.9, prometheus_client 0.21). |
| [`requirements/dev.txt`](requirements/dev.txt) | Зависимости для тестов и локальной разработки на Python 3.10–3.13: runtime-пакеты с ослабленными пинами (`PyYAML>=6.0.1`, `zeep>=4.3.1`, `legacy-cgi` для 3.13) + `pytest`, `pytest-cov`, `python-dotenv`. |
| [`pytest.ini`](pytest.ini) | Конфигурация pytest: `testpaths=tests`, маркер `integration`. |
| `.env`, `.env_dev` | URL внешних систем и пароли. Не коммитить реальные секреты. Файлы не включены в репозиторий — создаются локально на основе окружения. Для docker-compose обязательны `ONPREMISES_PASSWORD`, `URL_ONPREMISES_WORKSPACE`, `URL_ONPREMISES_BASE` (читаются при импорте [`src/structurizr.py`](src/structurizr.py)), а также `GATEWAY_URL`, `API_KEY`, `API_SECRET`. |
| [`certs/`](certs/) | PEM/CRT для встройки в Docker-образ (`update-ca-certificates`). |
| [`templates/`](templates/) | Jinja2-шаблоны: `workspace.dsl`, `terraform/main.jinja`. |
| [`tests/`](tests/) | Автоматические тесты на pytest + `TestClient`, смоук-скрипт `curl_ff_routes.sh` и ручной интеграционный скрипт `run_conversion2doc_fdm.py`. См. подробности ниже. |
| [`.github/workflows/`](.github/workflows/) | GitHub Actions: [`compose-smoke.yml`](.github/workflows/compose-smoke.yml) (сборка и запуск через docker-compose на PR в `main`/`master`), [`image.yml`](.github/workflows/image.yml) (multi-arch сборка и публикация образа в `ghcr.io` на push в `main`/`workflow_dispatch` после успешного smoke). |
| [`.devcontainer/`](.devcontainer/devcontainer.json) | Dev Container на базе `Dockerfile.test`; сам `Dockerfile.test` в репозиторий не входит (см. `.gitignore`), поэтому для запуска контейнера его нужно создать локально. |
| [`.bumpversion.cfg`](.bumpversion.cfg) | SemVer-версионирование через `bumpversion` (`commit = True`, `tag = True`); CI читает `current_version` из этого файла. |
| [`develop.md`](develop.md) | Соглашения о ветвлении, MR и версионировании. |
| [`fitness_check.md`](fitness_check.md) | Описание правил fitness functions по категориям. |
| [`src/src_fitness_functions/docs/testing_guide.md`](src/src_fitness_functions/docs/testing_guide.md) | Руководство по тестированию FF-эндпоинтов (форматы `details`, матрица «вход → выход», список эндпоинтов). |
| [`README.md`](README.md) | Этот документ. |

Каталог **[`tests/`](tests/)** — автотесты pytest:

| Файл | Назначение |
|------|------------|
| [`conftest.py`](tests/conftest.py) | sys.path для `src/` и корня репозитория; обязательные env-переменные; in-memory `FakeDocumentStore`; фикстуры `client`, `workspace_json` (из `tests/workspace.json`, при его отсутствии — минимальная модель с `workspace_cmdb`), `workspace_dsl_b64`, `fake_product`/`fake_product_without_workspace`, `uploaded_doc_id` (заливает тестовый workspace.dsl через `/api/v1/workspace/conversion2doc` и возвращает `doc_id`); autouse-фикстура `patch_external_services` подменяет Document Service, BeeAtlas, Structurizr CLI, Sparx, FF Manager, Vega VPS, SDK FDM Gateway. |
| [`test_health_and_metrics.py`](tests/test_health_and_metrics.py) | `/health`, `/actuator/prometheus`, `/openapi.json` (сверяет наличие всех маршрутов из раздела R). |
| [`test_workspace.py`](tests/test_workspace.py) | `validate`, `conversion`, `conversion2doc` (включая два вызова с разными `doc_id`), `POST /workspace`, `POST /api/v1/workspace` (создание для свежего продукта, 400/404/422). |
| [`test_fitness_functions.py`](tests/test_fitness_functions.py) | Использует `uploaded_doc_id`: `/api/v1/workspace/{docId}`, `/api/v1/workspace/{docId}/fdm`, `/api/v1/dsl2fdm`, `/api/v1/fitness-function/local/{docId}` (плюс ошибки 404/409 и контракт русских `details`). |
| [`test_fitness_compat.py`](tests/test_fitness_compat.py) | Совместимость агрегатора `collect_fitness_statuses` со старым набором кодов и порядком (28 кодов с `EA.0001`; `CX.*`, `DEP.04`, `ADR.02`, `PG.01` в агрегат не входят). |
| [`test_publishing_contracts.py`](tests/test_publishing_contracts.py) | Контракты публикации: URL, ключи payload и `source` для BeeAtlas/Sparx/Structurizr/FF Manager. |
| [`test_terraform.py`](tests/test_terraform.py) | `GET /api/v1/workspace/{docId}/terraform`, `POST /api/v1/workspace/terraform/generate`. |
| [`test_integration_sla.py`](tests/test_integration_sla.py) | `POST /api/v1/integration/sla`. |
| [`test_ff_adr_01.py`](tests/test_ff_adr_01.py) | `/health` и `POST /api/v1/ff/adr01` пакета `src_fitness_functions` (501 без `docId`, 200 с `docId`, 404 при NotFoundError, валидация UUID). |
| [`test_adr_nfr_utils.py`](tests/test_adr_nfr_utils.py), [`test_beeatlas_nfr.py`](tests/test_beeatlas_nfr.py), [`test_llm_client.py`](tests/test_llm_client.py), [`test_ff_adr_02.py`](tests/test_ff_adr_02.py) | ADR.02: извлечение ADR/НФТ, промпт и парсер LLM, `fetch_product_nfrs`, async LLM-клиент (URL/тело/HTTP-ошибки), эндпоинт (501/404/503, приём `202`, webhook с результатом, строки «связи не найдены», ошибка LLM в details, отсутствие в legacy-агрегаторе). |
| [`test_pg_01.py`](tests/test_pg_01.py) | PG.01: разбор критичности `CL_0`…`OP_4`, синхронный эндпоинт, PostgreSQL без учёта регистра, причины FAIL. |
| [`test_ff_cx_01.py`](tests/test_ff_cx_01.py), [`test_ff_cx_02.py`](tests/test_ff_cx_02.py), [`test_ff_cx_03.py`](tests/test_ff_cx_03.py) | CX.01–CX.03: проверки по модели (Person ↔ система/контейнеры, UI-технологии) и CX.03 по внешним API Products/CX; `ff_cx_builder.py` — общий билдер workspace для этих тестов. |
| [`test_ff_sq_01.py`](tests/test_ff_sq_01.py), [`test_ff_sq_02.py`](tests/test_ff_sq_02.py) | SQ.01–SQ.02: сопоставление `dynamicView` с каталогом TC (код API или без префикса продукта), структура `details` (TC, шаг, распознанный вызов, CMDB сторон), успешные строки для `dynamicView` без TC. |
| [`test_ff_cpb_01.py`](tests/test_ff_cpb_01.py) | CPB.01: перечень и коды из `responsibility` Capability API, product_id по alias, отсутствие workspace-only TC в успешном перечне, FAIL при technical/отсутствующем parent workspace-компонента. |
| [`test_ff_cpb_03.py`](tests/test_ff_cpb_03.py) | CPB.03: проверка `parents` по каталогу business capability BeeAtlas; отсутствующий parent, technical capability и недоступность каталога дают FAIL. |
| [`workspace.dsl`](tests/workspace.dsl) | Фикстура реального workspace; CMDB-код продукта — `fdmshowcaseapp` (в модели — `FDMSHOWCASEAPP`). JSON-фикстура `tests/workspace.json` в репозитории отсутствует — `conftest.workspace_json` подставляет минимальную модель. |
| [`run_conversion2doc_fdm.py`](tests/run_conversion2doc_fdm.py) | Ручной интеграционный прогон `conversion2doc → fitness-function` против запущенного backend (не pytest). |
| [`curl_ff_routes.sh`](tests/curl_ff_routes.sh) | Смоук-проверка FF-роутеров через `curl` (ожидает HTTP 200 при переданном `docId`). |

Каталог **[`src/`](src/)** — исполняемый код сервиса:

| Файл/папка | Назначение |
|------------|------------|
| [`main.py`](src/main.py) | Точка входа: создание `FastAPI`, Prometheus middleware (`http_requests_total`, `http_request_duration_seconds`), добавление корня репозитория и `src/` в `sys.path`, подключение 4 основных роутеров (`workspace`, `fitness_functions`, `terraform`, `integraion`) и 35 роутеров из `src/src_fitness_functions/api/` (health, ADR, API, CNT, CPB, CTX, CX, DEP, EA, GIT, PG, SQ, TECH), кастомный обработчик `RequestValidationError`, кастомизация OpenAPI, фильтр логов `uvicorn.access` для `/actuator/prometheus`. `uvicorn.run(app, host="0.0.0.0", port=8080)`. |
| [`structurizr.py`](src/structurizr.py) | Низкоуровневый клиент Structurizr On-Premises: HMAC-SHA256, `load_workspace`, `post_workspace`, `get_workspaces`, `get_workspace_cmdb`. ENV: `URL_ONPREMISES_BASE`, `URL_ONPREMISES_WORKSPACE`, `ONPREMISES_PASSWORD`. |
| [`routers/__init__.py`](src/routers/__init__.py) | Декораторы и хелперы логирования: `log_endpoint_call`, `log_key_milestone`, `log_error_with_details`, `log_function_entry/exit`, `log_http_request/response`. |
| [`routers/workspace.py`](src/routers/workspace.py) | Эндпоинты `/workspace`, `/api/v1/workspace`, `/api/v1/workspace/validate`, `/api/v1/workspace/conversion`, `/api/v1/workspace/conversion2doc`, `/api/v1/workspace/{docId}` (публикация JSON в Structurizr). |
| [`routers/fitness_functions.py`](src/routers/fitness_functions.py) | `/api/v1/workspace/{docId}/fdm`, `/api/v1/dsl2fdm`, `/api/v1/fitness-function/local/{docId}`. Публикация — `publish_architecture_data`; агрегат `/local` — `collect_fitness_statuses` (28 кодов, включая `EA.0001`); `publish_json_workspace` живёт в [`publishing/workspace.py`](src/structurizr_utils/publishing/workspace.py). |
| [`routers/terraform.py`](src/routers/terraform.py) | `GET /api/v1/workspace/{docId}/terraform`, `POST /api/v1/workspace/terraform/generate`; генерация HCL через шаблон + VegaVPS клиент. |
| [`routers/integraion.py`](src/routers/integraion.py) | `POST /api/v1/integration/sla` (REST/WSDL/Proto через `ApiLoader` из [`utils/api_loader.py`](src/structurizr_utils/utils/api_loader.py)). Имя файла содержит опечатку (`integraion` вместо `integration`) — исторически. |
| [`routers/utils.py`](src/routers/utils.py) | `decode_base64`, `convert_dsl2json` (через Structurizr CLI subprocess), типы `DSLWorkspace`, `ValidationError`, `ErrorDetail`, `SuccessResponse`. |
| [`structurizr_utils/`](src/structurizr_utils/) | Внутренняя «библиотека»: `publishing/` — записи во внешние системы, `models/` — DTO (Pydantic/TypedDict) и API-клиенты, `utils/` — общие хелперы (HMAC, `get_workspace_cmdb`, `ApiLoader`). Legacy-пакет `functions/` удалён. Подробная документация в [`src/structurizr_utils/readme.md`](src/structurizr_utils/readme.md) и [`src/structurizr_utils/models/README.md`](src/structurizr_utils/models/README.md). |

Каталог **[`src/src_fitness_functions/`](src/src_fitness_functions/)** — отдельный пакет fitness functions для FF Manager:

| Путь | Назначение |
|------|------------|
| [`__init__.py`](src/src_fitness_functions/__init__.py) | Маркер пакета. |
| [`config.py`](src/src_fitness_functions/config.py) | `Settings(BaseSettings)` — `gateway_url`, `api_key`, `api_secret`, `llm_*`, `adr02_max_adrs`, `adr02_concurrency`, `ff_manager_url`. Читает `.env`/`.env_dev` из корня репозитория через `SettingsConfigDict(env_file=..., extra="ignore")`. |
| [`beeatlas_api.py`](src/src_fitness_functions/beeatlas_api.py) | Единая точка **исходящего HTTP** для FF-пакета: Document Service, Capability/Products API (`fetch_capability_responsibility`, `fetch_product_infra_parents`, `fetch_product_by_code`, `fetch_product_info_v2` — критичность и технологии, `fetch_product_nfrs` — назначенные НФТ), CX API (`fetch_product_cj`), TechRadar, произвольные GET для спецификаций; `get_beeatlas_api()`, `get_workspace_json_cached`. |
| [`sdk/llm_client.py`](src/src_fitness_functions/sdk/llm_client.py) | Async-клиент корпоративной LLM (`POST {LLM_API_URL}/chat/completions`, Bearer, `enable_thinking`) на `httpx.AsyncClient` с ретраями. |
| [`sdk/adr_nfr_utils.py`](src/src_fitness_functions/sdk/adr_nfr_utils.py) | ADR.02: промпт «ADR + назначенные НФТ + паттерны», параллельные вызовы LLM (один на ADR), разбор JSON, строки ADR–НФТ и ошибки LLM. |
| [`sdk/ff_manager_client.py`](src/src_fitness_functions/sdk/ff_manager_client.py) | Колбэк результата ADR.02 в FF Manager: `POST {FF_MANAGER_URL}/api/v1/ff/webhook`. |
| [`api/document_cache.py`](src/src_fitness_functions/api/document_cache.py) | Кеш workspace по `docId` (TTL 15 мин, read-through); внутри вызывает `BeeAtlasAPI.get_workspace_document`. |
| [`api/techradar_cache.py`](src/src_fitness_functions/api/techradar_cache.py) | Кеш TechRadar (`/api/v1/tech`, `/api/v1/tech/product-tech`, TTL 15 мин, read-through); TECH.01–06, GIT.01. |
| [`api/health.py`](src/src_fitness_functions/api/health.py) | `GET /health`. |
| [`api/ff_adr_01.py`](src/src_fitness_functions/api/ff_adr_01.py) | `POST /api/v1/ff/adr01` — ADR.01: `documentation.decisions` из workspace по `docId` (`get_workspace_json_cached` → `document_cache`). |
| [`api/ff_adr_02.py`](src/src_fitness_functions/api/ff_adr_02.py) | `POST /api/v1/ff/adr02` — ADR.02: LLM-проверка ADR ↔ назначенные НФТ. Асинхронная внешняя проверка: `202` + webhook с результатом. |
| [`api/ff_cpb_01.py`](src/src_fitness_functions/api/ff_cpb_01.py) … [`ff_cpb_05.py`](src/src_fitness_functions/api/ff_cpb_05.py) | `POST /api/v1/ff/cpb01` … `cpb05` — CPB.01–CPB.05; логика в [`sdk/capability_utils.py`](src/src_fitness_functions/sdk/capability_utils.py). |
| [`sdk/capability_utils.py`](src/src_fitness_functions/sdk/capability_utils.py) | Парсинг TC/capability в workspace, вызов Capability через [`beeatlas_api`](src/src_fitness_functions/beeatlas_api.py), CPB.05 SQL к BeeAtlas (PostgreSQL); перед чтением `FDMDB_*` — подгрузка незаданных ключей из `.env`/`.env_dev` через `python-dotenv` (если пакет установлен). |
| [`sdk/api_utils.py`](src/src_fitness_functions/sdk/api_utils.py) | API.01–API.03 по workspace; загрузка спецификаций по URL через `BeeAtlasAPI` внутри `ApiSpecLoader`. |
| [`sdk/context_utils.py`](src/src_fitness_functions/sdk/context_utils.py) | CTX.01–CTX.03: `systemContextViews` и связи целевой softwareSystem по `productCode`. |
| [`api/ff_ctx_01.py`](src/src_fitness_functions/api/ff_ctx_01.py) … [`ff_ctx_03.py`](src/src_fitness_functions/api/ff_ctx_03.py) | `POST /api/v1/ff/ctx01` … `ctx03`; workspace через `get_workspace_json_cached`. |
| [`sdk/cx_utils.py`](src/src_fitness_functions/sdk/cx_utils.py) | CX.01–CX.02: UI-Person, person-related контейнеры, UI-технологии (по модели, без views; `_FRONTEND_LABELS` — список UI-технологий). CX.03: наличие CJ у продукта через `beeatlas_api` (Products + CX). |
| [`api/ff_cx_01.py`](src/src_fitness_functions/api/ff_cx_01.py) … [`ff_cx_03.py`](src/src_fitness_functions/api/ff_cx_03.py) | `POST /api/v1/ff/cx01` … `cx03`; CX.01/CX.02 — workspace через `get_workspace_json_cached`, CX.03 — без workspace (внешние Products + CX API). |
| [`sdk/deployment_utils.py`](src/src_fitness_functions/sdk/deployment_utils.py) | DEP.01–DEP.03: `deploymentNodes`, `deploymentViews`, сверка с CMDB. |
| [`api/ff_dep_01.py`](src/src_fitness_functions/api/ff_dep_01.py) … [`ff_dep_04.py`](src/src_fitness_functions/api/ff_dep_04.py) | `POST /api/v1/ff/dep01` … `dep04`; workspace через `get_workspace_json_cached`. DEP.04 — заглушка (возвращает одну строку `status: "stub"`, `check: true`). |
| [`sdk/git_utils.py`](src/src_fitness_functions/sdk/git_utils.py) | GIT.01: git/nexus/harbor URL контейнеров. |
| [`sdk/pg_utils.py`](src/src_fitness_functions/sdk/pg_utils.py) | PG.01: разбор критичности 0–3 и поиск `postgresql` в технологиях продукта. |
| [`sdk/ea_utils.py`](src/src_fitness_functions/sdk/ea_utils.py) | EA.0001: внешний доступ по deployment-узлам. |
| [`api/ff_ea_0001.py`](src/src_fitness_functions/api/ff_ea_0001.py) | `POST /api/v1/ff/ea0001`. |
| [`sdk/technology_utils.py`](src/src_fitness_functions/sdk/technology_utils.py) | TECH.01–TECH.06. |
| [`api/ff_tech_01.py`](src/src_fitness_functions/api/ff_tech_01.py) … [`ff_tech_06.py`](src/src_fitness_functions/api/ff_tech_06.py) | `POST /api/v1/ff/tech01` … `tech06`. |
| [`api/ff_git_01.py`](src/src_fitness_functions/api/ff_git_01.py) | `POST /api/v1/ff/git01`. |
| [`api/ff_pg_01.py`](src/src_fitness_functions/api/ff_pg_01.py) | `POST /api/v1/ff/pg01` — синхронная PG.01: критичность 0–3 и PostgreSQL в технологиях продукта. |
| [`sdk/sequence_utils.py`](src/src_fitness_functions/sdk/sequence_utils.py) | SQ.01–SQ.02: сверка `dynamicViews` с каталогом TC продукта (Capability API, `responsibility`); привязка TC к контейнерам не используется. |
| [`api/ff_sq_01.py`](src/src_fitness_functions/api/ff_sq_01.py), [`ff_sq_02.py`](src/src_fitness_functions/api/ff_sq_02.py) | `POST /api/v1/ff/sq01`, `sq02`. |
| [`sdk/http_client.py`](src/src_fitness_functions/sdk/http_client.py) | `HTTPClient` с retry-стратегией, логированием, типизированными исключениями. |
| [`sdk/auth.py`](src/src_fitness_functions/sdk/auth.py) | `AuthBase`, `JWTAuth`, `HMACAuth` (`HMAC-SHA256` + `Nonce` + `X-Authorization`), `NoAuth`. |
| [`sdk/exceptions.py`](src/src_fitness_functions/sdk/exceptions.py) | `GatewayException`, `AuthenticationError` (401), `AuthorizationError` (403), `NotFoundError` (404), `ValidationError` (400), `ServerError` (≥500), `TimeoutError`, `NetworkError`, `APIError`, `HMACValidationError`. |

**Иерархия зависимостей.** `src/main.py` → роутеры из `src/routers/` и `src/src_fitness_functions/api/`; роутеры → `structurizr_utils.{models,publishing,utils}` и SDK из `src_fitness_functions.sdk`; модели — независимые Pydantic/TypedDict-DTO. Циклических импортов нет; общая точка интеграции — `FastAPI` приложение в `main.py`.

### Высокоуровневая диаграмма

```mermaid
flowchart TB
    subgraph Clients["Клиенты"]
        CI["CI/CD pipelines"]
        UI["FDM UI / FF Manager"]
    end

    subgraph Backend["Structurizr Backend (port 8080)"]
        APP["FastAPI app<br/>src/main.py"]
        MW["Prometheus middleware"]
        R1["routers/workspace"]
        R2["routers/fitness_functions"]
        R3["routers/terraform"]
        R4["routers/integraion"]
        R5["src/src_fitness_functions/api"]
        SDK["src/src_fitness_functions/sdk<br/>HTTPClient + HMACAuth"]
    end

    subgraph Core["structurizr_utils"]
        PUB["publishing/<br/>внешние записи"]
        MOD["models/<br/>DTO + clients"]
        UTL["utils/<br/>HMAC, cmdb"]
    end

    subgraph External["Внешние системы"]
        STR["Structurizr<br/>On-Premises"]
        BEE["BeeAtlas"]
        DOC["Document Service"]
        TECH["TechRadar"]
        VEGA["Vega VPS"]
        SPX["Sparx EA"]
        FFM["FF Manager<br/>(FDM Gateway)"]
    end

    CI --> APP
    UI --> APP
    APP --> MW
    APP --> R1
    APP --> R2
    APP --> R3
    APP --> R4
    APP --> R5
    R5 --> SDK
    R1 --> Core
    R2 --> Core
    R3 --> Core
    R4 --> Core
    SDK --> FFM
    R1 --> STR
    R1 --> DOC
    R2 --> DOC
    R2 --> BEE
    R2 --> SPX
    R2 --> FFM
    R3 --> VEGA
    PUB --> TECH
    PUB --> BEE
```

---

## O — Operations

1. **Локальный запуск (без Docker):**
    ```bash
    python3 -m pip install -r requirements/base.txt
    cp .env_dev .env    # отредактировать URL внешних систем и секреты
    python3 src/main.py
    ```
    Минимально в `.env`/`.env_dev` должны быть `ONPREMISES_PASSWORD`,
    `URL_ONPREMISES_WORKSPACE`, `URL_ONPREMISES_BASE` (читаются при импорте
    [`src/structurizr.py`](src/structurizr.py)), `GATEWAY_URL`, `API_KEY`,
    `API_SECRET`; для ADR.02 — `LLM_API_URL`, `LLM_MODEL`, `LLM_API_KEY` и
    `FF_MANAGER_URL` (или `INTEGRATION_FF_MANAGER_URL`) для webhook.

    Для прогона тестов и сценариев с CPB.05 (подгрузка `FDMDB_*` из файла) рекомендуется также `python3 -m pip install -r requirements/dev.txt` (там есть `python-dotenv`). Smoke-проверка: `curl http://localhost:8080/health`, `curl http://localhost:8080/actuator/prometheus`, `open http://localhost:8080/docs`.

2. **Запуск в Docker:**
    ```bash
    docker compose up -d structurizr_backend
    docker compose logs -f structurizr_backend
    ```
    Образ собирается на платформе хоста. Для смены окружений редактировать [`.env_dev`](.env_dev).

3. **Запуск автотестов (pytest):**
    ```bash
    python3 -m pip install -r requirements/dev.txt
    python3 -m pytest                       # 207 тестов (216, если локально есть gitignored tests/test_adr02_batch.py); ~0.7s
    python3 -m pytest -v                    # подробный список
    python3 -m pytest --cov=src  # с покрытием
    ```
    Все внешние системы (Document Service, BeeAtlas, Structurizr CLI, Sparx, FF Manager, Vega VPS, FDM Gateway) подменены in-memory заглушками в [`tests/conftest.py`](tests/conftest.py); CLI/JVM/Postgres для запуска не требуется. Базовый сценарий каждого «документного» теста: фикстура `uploaded_doc_id` заливает `tests/workspace.dsl` через `POST /api/v1/workspace/conversion2doc`, получает `doc_id`, и тест уже работает с этим `doc_id`.

4. **Ручной интеграционный прогон цепочки `conversion2doc → fitness-function`** (нужен реально запущенный backend):
    ```bash
    python3 tests/run_conversion2doc_fdm.py \
      --base-url http://localhost:8080 \
      --dsl-file tests/workspace.dsl
    ```
    Скрипт делает `POST /api/v1/workspace/conversion2doc`, забирает `doc_id`, затем `POST /api/v1/fitness-function/local/{doc_id}?pipelineId=90011`.

5. **Сертификаты корпоративного PKI:** перед сборкой положить нужные `.crt` в [`certs/`](certs/) — образ выполняет `update-ca-certificates`. Для локального хоста рекомендуется выполнить `sudo update-ca-certificates` после установки корпоративного корневого сертификата.

6. **Изменение списка fitness functions:** для агрегированного прогона — добавить анализатор в [`src/src_fitness_functions/sdk/`](src/src_fitness_functions/sdk/) и вызов в `collect_fitness_statuses` ([`publishing/legacy.py`](src/structurizr_utils/publishing/legacy.py)). Для отдельного эндпоинта FF Manager — добавить `src/src_fitness_functions/api/ff_*.py`, подключить роутер в [`src/main.py`](src/main.py). Новый исходящий HTTP из `src_fitness_functions` — только через [`beeatlas_api.py`](src/src_fitness_functions/beeatlas_api.py) (или `HTTPClient` для Gateway), см. раздел **N**. Обновить таблицы в этом README (раздел **R** и при необходимости **E** / **S**).

7. **Изменение схемы внешних DTO** (`models_product.py`, `model_terraform.py`, …) — синхронизировать с актуальной OpenAPI BeeAtlas / TechRadar / Vega VPS, добавить запись в `CHANGELOG` (при наличии) и обновить раздел E этого Canvas.

8. **Версионирование:**
    ```bash
    bumpversion patch   # 1.0.0 → 1.0.1
    bumpversion minor   # 1.0.0 → 1.1.0
    bumpversion major   # 1.0.0 → 2.0.0
    ```

9. **Мониторинг:** Prometheus scrape `/actuator/prometheus`; обращать внимание на `http_requests_total{status_code=~"5.."}` и `http_request_duration_seconds_bucket` для долгих CLI/HMAC вызовов.

---

## N — Norms

- **Исходящий HTTP в [`src/src_fitness_functions/`](src/src_fitness_functions/)** (роутеры `ff_*`, [`document_cache`](src/src_fitness_functions/api/document_cache.py), модули [`sdk/`](src/src_fitness_functions/sdk/) под этот контур): **не** вызывать `requests`, `httpx`, `urllib.request` и аналоги напрямую к внешним URL. Document Service, Capability backend и загрузка текста спецификаций по HTTP(S) — **только** через [`beeatlas_api.py`](src/src_fitness_functions/beeatlas_api.py) (`BeeAtlasAPI`, `get_beeatlas_api`, `get_workspace_json_cached`); новые REST-интеграции того же класса (таймауты, `verify`, единообразие) — расширять этот файл/класс. **Исключение:** вызовы **FDM Gateway** (подписанный HMAC) — только через [`HTTPClient`](src/src_fitness_functions/sdk/http_client.py) и [`HMACAuth`](src/src_fitness_functions/sdk/auth.py), без параллельного «голого» `requests` к тем же endpoint. Не-HTTP протоколы (например PostgreSQL для CPB.05, subprocess Structurizr CLI) правилом не ограничиваются.
- Новые Python-зависимости — добавлять в [`requirements/base.txt`](requirements/base.txt) с явной версией и обоснованием в MR (зачем нужна, альтернативы, лицензия). Не использовать `>=` без верхней границы.
- Любое **breaking** изменение публичного API (изменение пути, метода, схемы тела, кода ответа) — увеличение минорной версии `bumpversion minor` и описание в OpenAPI; для обратной несовместимости — мажорное обновление и переходный период.
- Чувствительные данные — только через ENV (или секрет CI). В коде, логах, тестовых фикстурах и комментариях секретов быть не должно; «тестовые» токены в комментариях ([`routers/terraform.py`](src/routers/terraform.py)) — удалять при чистке.
- Логирование длинных тел — через `*_log_request/_log_response` SDK (обрезка до 500/1000 символов). Не логировать полностью workspace JSON и Terraform HCL на уровне INFO в проде.
- Изменения публичной схемы fitness functions → обновлять таблицу в разделе **R** и при необходимости [`src/structurizr_utils/readme.md`](src/structurizr_utils/readme.md) (локальный агрегатор) / соответствующие `ff_*` в `src/src_fitness_functions/api/`. Новый исходящий HTTP из `src_fitness_functions` — см. первый пункт раздела **N** ([`beeatlas_api.py`](src/src_fitness_functions/beeatlas_api.py) / `HTTPClient` для Gateway).
- Не ослаблять валидацию (Pydantic, base64 → DSL → CLI) ради временных фиксов: фитнес-проверки и публикация в Structurizr полагаются на корректность входных данных.
- Структуру эндпоинтов держать единообразной: путь начинается с `/api/v1/...`, исключения (`/workspace`, `/health`, `/actuator/...`) — задокументированы здесь.

---

## Safeguards

- **HMAC и пароли** — только из ENV (`ONPREMISES_PASSWORD`, `API_KEY`, `API_SECRET`, Vega-токен). Не коммитить значения `.env`; перед `git add` проверять `git status` на `.env*`.
- **SSL/TLS:** для корпоративных сервисов с self-signed/корпоративным CA — встраивать сертификаты в образ (см. [`certs/`](certs/)) или указывать `REQUESTS_CA_BUNDLE`. Текущий код в части мест использует `verify=False` (`structurizr.py`, `http_client.py`) — это допустимо только до развёртывания корпоративного CA; в проде включать проверку SSL.
- **Изоляция временных файлов:** все DSL/JSON пишутся в `tempfile.gettempdir()` и удаляются после операции; не выгружать пользовательские DSL в долгоживущие пути.
- **Маскирование PII/секретов в логах:** не логировать тела `*/fdm`, `*/dsl2fdm`, `*/terraform/*` целиком; для production-окружения снижать уровень логирования SDK с `INFO`/`DEBUG` до `WARNING` (см. [`HTTPClient._log_request/_log_response`](src/src_fitness_functions/sdk/http_client.py)).
- **Аутентификация публичного API:** в текущей реализации эндпоинты Structurizr Backend не требуют авторизации клиента. Перед выводом наружу из внутреннего периметра — закрыть API gateway/ingress-аутентификацией (mTLS, OAuth2, API-ключ), особенно `*/fdm`, `*/dsl2fdm`, `*/terraform/*`, которые приводят к публикации/изменению внешних систем.
- **Защита от перегрузки CLI:** `convert_dsl2json` и `publish_json_workspace` запускают внешний JVM-процесс (`structurizr.sh`). Не вызывать массово в одном инстансе без очереди — добавлять backpressure на уровне ингресса.
- **Тесты и проверки (фактическое состояние репозитория):**
    - В [`tests/`](tests/) лежит pytest-набор, покрывающий ключевые маршруты раздела R (см. таблицу в Structure → `tests/`). Запуск: `python -m pytest` (зависимости из [`requirements/dev.txt`](requirements/dev.txt)).
    - Внешние системы в тестах подменены in-memory заглушками: для запуска не требуется JDK/Structurizr CLI/Postgres/сеть. Базовый сценарий — заливка `tests/workspace.dsl` через `POST /api/v1/workspace/conversion2doc` (фикстура `uploaded_doc_id`) и проверки с полученным `doc_id`, как и описано в этом README.
    - GitLab CI (`.gitlab-ci.yml`) в репозитории **отсутствует**. Настроены GitHub Actions (см. [`.github/workflows/`](.github/workflows/)):
        - [`compose-smoke.yml`](.github/workflows/compose-smoke.yml) — на `pull_request` в `main`/`master` собирает образ, поднимает `docker compose up --wait`, сохраняет логи как artifact;
        - [`image.yml`](.github/workflows/image.yml) — на `push` в `main`, `workflow_dispatch` и после успешного Smoke test собирает multi-arch образ (`linux/amd64`, `linux/arm64`) и публикует его в `ghcr.io/<repository>` с тегами `<version>` (из [`.bumpversion.cfg`](.bumpversion.cfg)) и `latest`.
        - Отдельного job для `pytest` в workflows нет — тесты запускаются локально/MR; при необходимости добавьте job `backend:test`:
            1. `python -m pip install -r requirements/dev.txt`,
            2. `python -m py_compile src/main.py src/structurizr.py src/routers/*.py src/structurizr_utils/**/*.py src/src_fitness_functions/**/*.py`,
            3. `python -m pytest --tb=short`.
    - Для **каждого** нового или изменённого эндпоинта — добавлять/править тест **в том же MR**: успешный сценарий + ключевые ошибочные статусы (`400`/`404`/`409`/`422`). При снятии эндпоинта — удалять тест или помечать `pytest.mark.skip(reason="deprecated")`.
    - Интеграционная регрессия против реальной среды — ручной скрипт [`tests/run_conversion2doc_fdm.py`](tests/run_conversion2doc_fdm.py) (выполняется отдельно, не в pytest-наборе).
- **Чувствительные внешние вызовы** (Vega VPS apply/plan, Structurizr push, FF Manager assessments) — выполнять только из защищённых пайплайнов с подтверждением; не запускать из публично доступного UI без аудита.
