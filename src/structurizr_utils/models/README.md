# Structurizr Models

Модели данных и клиенты для интеграции с внешними системами архитектурной платформы.

## 📁 Структура директории

```
models/
├── README.md                    # Данный файл
├── __init__.py                  # Реэкспорт моделей system-service
├── model_beeatlas.py            # System / Container / Interface / Method для публикации
├── model_capability.py          # Клиент Capability API BeeAtlas
├── model_documents.py           # Клиент Document Service
├── model_system_service.py      # Клиент System Service API
├── model_terraform.py           # Модели Terraform-ресурсов
├── model_vega_vps.py            # Модели Vega VPS API
├── models_product.py            # Модели продуктов, связей и FF Manager
└── models_workspace.py          # Модели workspace для REST API
```

## 🎯 Обзор модулей

### model_beeatlas.py — модели публикации

Модели `System`, `Container`, `Interface`, `Method`, `TechnicalCapability`,
`SystemLink`, `SystemPurpose` используются пакетом
[`structurizr_utils.publishing`](../publishing/) для публикации архитектуры в
BeeAtlas и Sparx.

### models_product.py — продукты и API

Модели продуктов и связей: `Product`, `ProductDTO`, `InterfaceDTO`, `MethodDTO`,
`SLADTO`, `ProductRelationNewDTO`, `ProductRelationsNewRequestDTO`,
`FitnessFunctionClient`.

Ключевые функции:

- `get_product(code)` — карточка продукта из BeeAtlas;
- `get_products()` — список продуктов;
- `get_product_infra(name)` — инфраструктурные родители из Products API (DEP.03);
- `get_product_containers(cmdb)` — контейнеры продукта;
- `get_product_tc_implementation(product_id)` — id реализованных TC;
- `put_product_relations(...)` — публикация связей продукта;
- `post_product_tech_relation(...)` — связь продукта с технологией;
- `patch_product(...)` / `put_product(...)` — обновление продукта.

### model_capability.py — Capability API

`CapabilityClient` и DTO (`ResponsibilityCapabilityDTO`, `PutTechCapabilityDTO`)
для публикации и чтения технических возможностей BeeAtlas.

### model_documents.py — документы

- `get_document(document_id, user_id=None, user_roles=None)` — получение workspace JSON;
- `upload_file(path_name, doc_type, file_path, is_public=True, ...)` — загрузка файла;
- `upload_workspace_json(json_dict, is_public=True, ...)` — сохранение workspace JSON (возвращает `doc_id`).

### model_system_service.py — System Service API

`SystemServiceClient` и модели `System`, `Container`, `Interface`, `Method`,
`SystemPurpose`, `SystemAssessmentResult`, `MethodSLA` и др.

Ключевые методы: `search_systems`, `get_systems`, `get_system`, `update_system`,
`get_system_purpose`, `get_system_e2e`, `get_system_assessments`,
`create_system_assessment`, `get_system_monitoring`, `update_system_monitoring`,
`get_system_provided_apis`, `set_method_sla`.

### model_terraform.py — Terraform

Модели ресурсов: `ResourceBase`, `Vm` (`vega_server`), `PostgreSQL`
(`vega_postgresql`), `MongoDB`, `Redis`, `KafkaCluster` (кластер + топики),
`GeneralResource` (дженерик для остальных типов) и контейнер `Resources`
(`resources: Optional[List]`). У ресурсов — `check_errors()` и `parse()` для
валидации и разбора параметров.

### model_vega_vps.py — Vega VPS

DTO ресурсов Vega: `Address`, `Flavor`, `Image`, `Region`, `Server`, `Volume`,
`Quota` и связанные create/update-модели; клиент `VegaVPSClient` с методами
`get_flavors`, `get_images`, `get_regions`.

### models_workspace.py — workspace REST

`RestProduct`, `RestWorkspace` — тела запросов/ответов эндпоинтов workspace.

## 🔧 Использование

### Публикация архитектуры

```python
from structurizr_utils.publishing.legacy import publish_architecture_data

publish_architecture_data(
    data=workspace_json,
    cmdb="MY_SYSTEM",
    product_id=123,
    url_sparx="https://sparx.example.com",
)
```

### Продукт и связи

```python
from structurizr_utils.models.models_product import get_product, put_product_relations

product = get_product("MY_SYSTEM")
```

### System Service

```python
from structurizr_utils.models.model_system_service import SystemServiceClient

client = SystemServiceClient(base_url="https://system-service.example.com")
resp = client.get_system("MY_SYSTEM")
system = resp.get("data")
```

## 📝 Примечания

- Pydantic v2 (`BaseModel`) — `model_beeatlas`, `model_terraform`,
  `model_vega_vps`, `models_product`, `models_workspace`; `model_capability` и
  `model_system_service` описаны через `TypedDict`.
- HTTP-клиенты не кешируют состояние: источник истины — внешние сервисы.
- Удалённые в рамках отказа от legacy-механизма модели (`model_techradar`,
  `model_graph`, `model_camunda`, `model_arch_patterns`, `model_observability`,
  `model_rule_compiler`) больше не используются.
