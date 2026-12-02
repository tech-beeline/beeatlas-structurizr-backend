# Structurizr Utils

Комплексная библиотека для работы с архитектурными моделями Structurizr DSL, включающая функции проверки качества архитектуры, модели данных для интеграции с внешними системами и вспомогательные утилиты.

## 📁 Структура проекта

```
structurizr_utils/
├── __init__.py                 # Маркер пакета
├── readme.md                   # Данный файл
├── publishing/                 # Записи во внешние системы (BeeAtlas, Sparx, Structurizr, FF Manager)
│   ├── __init__.py
│   ├── api.py                  # Публикация API-системы
│   ├── assessments.py          # Оценки в Sparx и FF Manager
│   ├── capability.py           # Публикация TC и связей
│   ├── legacy.py               # Compat-агрегатор старых fitness-функций
│   ├── technology.py           # Связи продукта с TechRadar
│   └── workspace.py            # CLI push workspace в Structurizr
├── models/                     # Модели данных и клиенты API
│   ├── README.md               # 📖 [Документация моделей данных](./models/README.md)
│   ├── __init__.py             # Реэкспорт моделей system-service
│   ├── model_beeatlas.py       # Модели System/Container/Interface/Method для публикации
│   ├── model_capability.py     # Клиент Capability API BeeAtlas
│   ├── model_documents.py      # Клиент системы документов
│   ├── model_system_service.py # Клиент system-service
│   ├── model_terraform.py      # Модели Terraform ресурсов
│   ├── model_vega_vps.py       # Модели Vega VPS API
│   ├── models_product.py       # Модели продуктов и API
│   └── models_workspace.py     # Модели workspace данных
└── utils/                      # Вспомогательные утилиты
    ├── README.md               # 📖 [Документация утилит](./utils/README.md)
    ├── __init__.py
    ├── api_loader.py           # Загрузка OpenAPI/proto/WSDL для /api/v1/integration/sla
    ├── structurizr.py          # Утилиты для работы с Structurizr API
    └── utils.py                # Общие утилиты
```

## 🎯 Основные возможности

### 🔍 **Проверки архитектуры** ([src_fitness_functions/sdk](../src_fitness_functions/sdk))
Единый движок вычислений; legacy-пакет `functions/` удалён:

- **CPB.01-05** — технические возможности (`sdk/capability_utils.py`)
- **CTX.01-03** — контекстные диаграммы (`sdk/context_utils.py`)
- **CX.01-03** — взаимодействие пользователя, UI-технологии и CJ (`sdk/cx_utils.py`; CX.03 — по внешним API)
- **DEP.01-03** — диаграммы размещения (`sdk/deployment_utils.py`); **DEP.04** — заглушка
- **EA.0001** — выход в интернет по deployment-узлам (`sdk/ea_utils.py`)
- **API.01-03** — API и SLA (`sdk/api_utils.py`)
- **ADR.01** — архитектурные решения (`sdk/adr_utils.py`); **ADR.02** — LLM-проверка реализации НФТ (`sdk/adr_nfr_utils.py`, `sdk/llm_client.py`)
- **TECH.01-06** — технологии TechRadar (`sdk/technology_utils.py`)
- **SQ.01-02** — динамические диаграммы (`sdk/sequence_utils.py`)
- **CNT.01-03 / GIT.01** — контейнеры и git (`sdk/container_utils.py`, `sdk/git_utils.py`)
- **PG.01** — PostgreSQL у критичных приложений (`sdk/pg_utils.py`, синхронная, без workspace)

### 🏗️ **Модели данных** ([models/](./models/README.md))
Интеграция с внешними системами:

- **BeeAtlas Products** — продукты, API и публикация
- **Capability API** — технические возможности
- **Documents Service** — документы
- **system-service** — интеграция с system-service
- **Terraform** — инфраструктура
- **Vega VPS** — виртуальные серверы

### 🛠️ **Вспомогательные утилиты** ([utils/](./utils/README.md))
Базовые функции для работы с Structurizr:

- **structurizr.py** - Аутентификация и работа с Structurizr API
- **utils.py** - Общие утилиты для работы с данными

## 🚀 Быстрый старт

### Установка зависимостей

```bash
pip install -r requirements/base.txt
```

### Базовое использование

```python
from src_fitness_functions.sdk.capability_utils import analyze_cpb03_workspace
from structurizr_utils.publishing.legacy import publish_architecture_data
from structurizr_utils.utils.utils import load_workspace

# Загрузка workspace
data = load_workspace("workspace.json")

# Проверка технических возможностей (новый движок)
is_check, rows = analyze_cpb03_workspace(data, "MY_SYSTEM")

# Публикация capabilities / технологий / API в BeeAtlas и Sparx
publish_architecture_data(
    data=data,
    cmdb="MY_SYSTEM",
    product_id=123,
    url_sparx="https://backend.example.com",
)
```

## 📊 Статистика проекта

| Директория | Файлов | Строк кода | Основное назначение |
|------------|--------|------------|-------------------|
| **publishing/** | 7 | 1,089 | Записи во внешние системы |
| **models/** | 9 | 3,756 | Модели данных и API |
| **utils/** | 4 | 417 | Вспомогательные утилиты |
| **Всего** | **20** | **5,262** | **Архитектурная платформа** |

## 🔧 Архитектурные проверки

### Система оценок (Fitness Functions)

Каждая проверка возвращает `(is_check, rows)`, где `rows` — список словарей
для поля `details` ответа API:

| Поле | Смысл |
|------|-------|
| `code` | Код проверки или объекта (например, `CTX.01`, id контейнера/environment) |
| `name` | Наименование / пояснение |
| `status` | `OK`, `FAIL`, `SKIP` или `stub` |
| `check` | `true` — элемент прошёл проверку, `false` — нарушение |

Агрегированный результат (`FitnessStatus` в `publishing/legacy.py`) дополнительно
содержит `assessmentDescription`, `resultDetails` (HTML) и `assessmentObjects` —
это контракт публикации в Sparx/FF Manager. Отдельных статусов `WARN`/`INFO` в
коде нет.

## 📋 Детальное описание Fitness Functions

Система проверки качества архитектуры включает в себя комплексный набор функций пригодности (Fitness Functions), каждая из которых проверяет определенный аспект архитектурной модели в расширенной C4 Structurizr DSL нотации.

### 🎯 **Технические возможности (Capability Functions)**

#### **CPB.01** - Определены технические возможности продукта
**Логика проверки**: перечень TC берётся из landscape по Capability API
(`BeeAtlasAPI.fetch_capability_responsibility`). Числовой `id` продукта
определяется по alias через Products API; отдельная переменная окружения не
нужна. В деталях `code` — ровно код из API. Capability-компоненты Structurizr
не добавляются в успешный перечень: для них есть CPB.02–CPB.04. Дополнительно
проверяются `parents` полных capability-компонентов workspace: technical
capability или отсутствующий parent даёт FAIL-строку и `isCheck=false`.

#### **CPB.02** - Для всех внешних интеграций определены TC
**Логика проверки**: 
1. Анализирует все внешние системы (с `properties.cmdb != текущая_система`)
2. Находит контейнеры с исходящими связями к внешним системам
3. Проверяет наличие компонентов типа `capability` в этих контейнерах
4. Проверяет контейнеры с входящими связями от внешних систем

#### **CPB.03** - Есть capability в Structurizr
**Логика проверки**: Проверяет наличие хотя бы одного компонента с типом `capability` в модели Structurizr и валидность его `parents`: каждый parent должен присутствовать в каталоге business capability BeeAtlas и не быть technical capability. При публикации добавляет префикс `{cmdb}.` к кодам capabilities.

#### **CPB.04** - Опубликованные TC правильно спозиционированы в ФДМ
**Логика проверки**: Проверяет установленных для TC родителей. Если родителем является группировка или домен - фиксирует ошибку.

#### **CPB.05** - Описания TC сформированны в соответствии с методикой
**Логика проверки**: Проверяет наличие TC с оценками "0","1","2" в DB BeeAtlas. если нахожит - фиксирует ошибку. Если все TC имеют оценки > 2, фиксирует прохождение ФФ. Если оцененных TC нет - проверка не проводится.

### 🏗️ **Контекстные диаграммы (Context Functions)**

#### **CTX.01** - Создана диаграмма контекста
**Логика проверки**: Ищет в `views.systemContextViews` диаграммы контекста для целевой системы. Проверяет наличие:
- `softwareSystemId` соответствующий целевой системе
- `title` - название диаграммы
- `key` - уникальный ключ диаграммы

#### **CTX.02** - Все связи на диаграмме контекста должны быть подписаны
**Логика проверки**: Анализирует все `relationships` системы и проверяет наличие непустого поля `description` для каждой связи.

#### **CTX.03** - Все связи на диаграмме контекста должны иметь технологию взаимодействия
**Логика проверки**: Анализирует все `relationships` системы и проверяет наличие непустого поля `technology` для каждой связи.

### 🚀 **Диаграммы размещения (Deployment Functions)**

#### **DEP.01** - Наличие хотя бы одного Deployment Environment
**Логика проверки**: Анализирует `model.deploymentNodes` и проверяет наличие непустого поля `environment` для каждого узла развертывания.

#### **DEP.02** - Наличие хотя бы одной Deployment диаграммы
**Логика проверки**: Ищет в `views.deploymentViews` диаграммы развертывания. Проверяет наличие:
- `title` - название диаграммы
- `key` - уникальный ключ диаграммы

#### **DEP.03** - DeploymentEnvironment ссылается на мнемонику экземпляра в CMDB
**Логика проверки**: листовые VM-узлы (с `properties.host` или `name`) сверяются с CMDB через Products API (`BeeAtlasAPI.fetch_product_infra_parents`, FDM Gateway); потомки узлов с `properties.type`, содержащим `k8s`/`vm`, не проверяются. Если узлов для сверки нет — одна строка `DEP.03` FAIL.

#### **DEP.04** - Правильно задана макросегментация Protected/DMZ STD/NST Operations/RND
**Логика проверки**: *Заглушка* — возвращает одну строку `status: "stub"`, `check: true`; в агрегат не входит.

### 🔌 **API и SLA (API Functions)**

#### **API.01** - У приложения есть опубликованные API
**Логика проверки**: Ищет компоненты с `properties.type = "api"` в контейнерах. Проверяет:
- Наличие `properties.api_url` - URL спецификации API
- Наличие `properties.protocol` - тип протокола (rest, grpc, soap, wsdl)
- Загрузку методов из спецификации через `ApiLoader`

#### **API.02** - Для некоторых методов определен SLA
**Логика проверки**: Анализирует properties компонентов API на наличие SLA метрик:
- Старый формат: `metadata` в `customElements` с ключами RPS, LATENCY, ERROR_RATE
- Новый формат: properties вида `METHOD PATH=RPS=100;LATENCY=50;ERROR_RATE=0.01;TC=capability_code`

#### **API.03** - У каждого TC есть спецификация
**Логика проверки**: Для интерфейсов с `properties.implements` (код TC)
проверяется непустое `properties.specification` (URL спецификации); нарушение —
TC без `api_url`.



### 📋 **Архитектурные решения (ADR Functions)**

#### **ADR.01** - Наличие хотя бы одного ADR
**Логика проверки**: Анализирует `documentation.decisions` и проверяет наличие хотя бы одного архитектурного решения с:
- `id` - уникальный идентификатор
- `title` - название решения
- `content` - содержание решения

### 🛠️ **Технологии (Technology Functions)**

#### **TECH.01** - Все технологии продукта есть в техрадаре
**Логика проверки**: 
1. Загружает все технологии из TechRadar API
2. Анализирует `technology` поля в контейнерах и связях
3. Проверяет соответствие технологий с техрадаром
4. Исключает контейнеры с `properties.source = "landscape"`

#### **TECH.02** - В продукте нет технологий в статусе HOLD
**Логика проверки**: Проверяет, что все используемые технологии имеют статус отличный от "hold" в техрадаре.

#### **TECH.03** - У всех контейнеров есть технологии
**Логика проверки**: Анализирует все контейнеры (кроме внешних) и проверяет наличие непустого поля `technology`.

#### **TECH.04** - Приложение не использует протоколов в статусе hold
**Логика проверки**: Анализирует технологии в связях (`relationships.technology`) и проверяет их статус в техрадаре (сектор 3 - протоколы).

#### **TECH.05** - У всех взаимодействий указаны протоколы из техрадара
**Логика проверки**: Проверяет, что все технологии в связях присутствуют в техрадаре в секторе протоколов.

#### **TECH.06** - Технологии найденные по мониторингу продуктивной среды и Git описаны в архитектуре
**Логика проверки**: 
1. Загружает технологии продукта из TechRadar (`/api/v1/tech/product-tech`, кеш `techradar_cache`)
2. Сравнивает с технологиями, найденными в архитектурной модели
3. Проверяет соответствие технологий из мониторинга с описанными в архитектуре

### 🔄 **Динамические диаграммы (Sequence Functions)**

#### **SQ.01** - Для всех technical capability указаны sequence
**Логика проверки**: 
1. Загружает technical capabilities продукта из Capability API (`responsibility`; карточка продукта по alias → числовой `id` → `/tech-capabilities/product/{id}`)
2. Ищет соответствующие `dynamicViews` в `views.dynamicViews`
3. Проверяет соответствие ключей диаграмм с кодами capabilities: точный код API или без префикса продукта (`MOBILEAPP.0013` ↔ `0013`)

#### **SQ.02** - Все вызовы содержат HTTP запросы
**Логика проверки**:
1. Сопоставляет `dynamicViews` с TC каталога по `key`: точный код API или без префикса продукта (`MOBILEAPP.0013` ↔ `0013`)
2. Анализирует `dynamicViews.relationships` (без фильтра по технологии — SOAP/Tuxedo тоже проверяются)
3. Проверяет формат описания через регулярное выражение `(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS) .*`
4. Для dynamicView без TC в каталоге добавляет успешную строку с пустым `code`, `step: 0` и пояснением в `name`

### 📦 **Контейнерная модель (Container Functions)**

#### **CNT.01** - Наличие в модели контейнеров для системы
**Логика проверки**: Анализирует `containers` целевой системы и проверяет наличие хотя бы одного контейнера.

#### **CNT.02** - Наличие в хотя бы одной диаграммы контейнеров
**Логика проверки**: Ищет в `views.containerViews` диаграммы контейнеров для целевой системы по `softwareSystemId`.

#### **CNT.03** - Все вызовы между контейнерами имеют технологию
**Логика проверки**: Анализирует все `relationships` контейнеров и системы, проверяя наличие непустого поля `technology`.

#### **GIT.01** - Наличие в модели git репозитория
**Логика проверки**: 
1. Исключает контейнеры с инфраструктурными технологиями
2. Проверяет наличие `url` поля с git репозиторием
3. Анализирует `properties.structurizr.dsl.identifier` для генерации кодов

`SEC.01` и `PAT.01` удалены без замены.

### 👤 **Пользовательские сценарии (CX Functions)**

#### **CX.01** - Взаимодействие пользователя с системой
**Логика проверки**: ищет Person со связью в любом направлении к целевой
`softwareSystem` или её контейнерам (по модели, без views).

#### **CX.02** - Технологии UI
**Логика проверки**: у person-related контейнеров поле `technology` должно
содержать label из списка UI-технологий (`_FRONTEND_LABELS`: React, Angular,
Vue, Next.js, HTML, CSS, JavaScript, TypeScript и др.). Если person-related
контейнеров нет — проверка не требуется (`check: true`).

#### **CX.03** - Customer Journey на BPMN, не черновики
**Логика проверки**: по внешним API (Products + CX) запрашиваются CJ продукта;
успех — есть хотя бы один CJ с `bpmn = true` и `draft = false`. Модель
workspace не используется, `docId` игнорируется.

### 🌐 **Выход в интернет и PostgreSQL**

#### **EA.0001** - Приложение имеет выход в интернет
**Логика проверки**: по каждому `deploymentEnvironment` ищутся внешние IP
(`properties.ip`, `properties.external_ip`) или host `*.beeline.ru`; успех —
хотя бы на одном стенде. Входит только в агрегат `/local`.

#### **PG.01** - PostgreSQL у критичных приложений
**Логика проверки**: критичность продукта 0–3 и наличие технологии PostgreSQL
в карточке продукта (`/product/api/v2/product/{code}/info`). Синхронная, без
workspace и `docId`.

### 🔍 **Расширения C4 Structurizr DSL**

Система поддерживает расширения базовой C4 модели через properties компонентов:

- **`properties.type`** - тип компонента (capability, api, etc.)
- **`properties.code`** - уникальный код компонента
- **`properties.parents`** - родительские элементы
- **`properties.tc`** - код технической возможности
- **`properties.api_url`** - URL API спецификации
- **`properties.protocol`** - тип протокола (rest, grpc, soap, wsdl)
- **`properties.source`** - источник компонента (landscape, external)
- **`properties.external_name`** - внешнее имя для интеграции
- **`properties.structurizr.dsl.identifier`** - DSL идентификатор
- **SLA properties** - метрики производительности в формате `METHOD PATH=RPS=100;LATENCY=50;ERROR_RATE=0.01`

### Примеры проверок

```python
from src_fitness_functions.sdk.capability_utils import analyze_cpb03_workspace
from src_fitness_functions.sdk.technology_utils import analyze_tech01_workspace

# Проверка технических возможностей
is_check, rows = analyze_cpb03_workspace(workspace_data, "MY_SYSTEM")

# Проверка технологий
tech_ok, tech_rows = analyze_tech01_workspace(workspace_data, "MY_SYSTEM")

for row in rows:
    print(row["code"], row.get("name"), row["check"])
```

## 🌐 Интеграции

### Внешние системы
- **Structurizr** — основная платформа архитектурного моделирования
- **BeeAtlas** — продукты, Capability API и TechRadar
- **Terraform** — управление инфраструктурой
- **Vega VPS** — виртуальные серверы
- **Sparx / FF Manager** — публикация архитектуры и результатов проверок

### Поддерживаемые форматы
- **Structurizr DSL** - основной формат моделей
- **JSON** - обмен данными
- **YAML** - конфигурация
- **OpenAPI/Swagger** - спецификации API
- **WSDL** - SOAP сервисы
- **Protocol Buffers** - gRPC сервисы

## 📝 Конфигурация

### Переменные окружения

```bash
# Structurizr On-Premises (читаются при импорте src/structurizr.py)
ONPREMISES_PASSWORD=your_password
URL_ONPREMISES_BASE=https://structurizr.example.com/api
URL_ONPREMISES_WORKSPACE=https://structurizr.example.com/api/workspace

# Backend сервисы
GATEWAY_URL=https://gateway.example.com
API_KEY=your_api_key
API_SECRET=your_api_secret
URL_PRODUCTS=https://products.example.com
URL_DOCUMENTS=https://documents.example.com
URL_SPARX=https://sparx.example.com
CAPABILITY_API_URL=https://capability.example.com

# DB BeeAtlas (CPB.05)
FDMDB_SERVER=host
FDMDB_DB=db_name
FDMDB_USERNAME=username
FDMDB_PASS=password
```

## 🧪 Тестирование

### Запуск проверок

```bash
pytest -q

python -c "
from src_fitness_functions.sdk.capability_utils import analyze_cpb03_workspace
from structurizr_utils.utils.utils import load_workspace

data = load_workspace('workspace.json')
is_check, rows = analyze_cpb03_workspace(data, 'MY_SYSTEM')
for row in rows:
    print(row['code'], row['check'])
"
```

## 📚 Документация

### Подробная документация по модулям:

- 📖 **[Models](./models/README.md)** — модели данных и API-клиенты
- 📖 **[Utils](./utils/README.md)** — вспомогательные утилиты
- 📖 **[Fitness functions](../src_fitness_functions/sdk/)** — единый движок проверок

### Дополнительные ресурсы:

- [Structurizr DSL Documentation](https://structurizr.com/dsl)
- [C4 Model](https://c4model.com/)
- [Pydantic Documentation](https://pydantic-docs.helpmanual.io/)

## 🔒 Безопасность

### Аутентификация
- HMAC-SHA256 для Structurizr On-Premises и FDM Gateway;
- JWT для Vega VPS;
- пароль (`ONPREMISES_PASSWORD`) для создания/списка workspace.

### SSL/TLS
- В ряде клиентов используется `verify=False` (корпоративные self-signed
  сертификаты); для production задавайте `REQUESTS_CA_BUNDLE` или включайте
  проверку TLS.

## 🚀 Производительность

### Оптимизации
- кэш каталога TechRadar (`src_fitness_functions/api/techradar_cache.py`);
- разобранная модель workspace переиспользуется между проверками в агрегаторе;
- HTTP-клиенты с таймаутами и повторным использованием соединений.

### Мониторинг
- структурированное логирование;
- метрики Prometheus в backend (`/actuator/prometheus`).


### Известные проблемы
- Требуется настройка SSL сертификатов
- Некоторые проверки требуют доступа к внешним сервисам
- Производительность зависит от размера архитектурных моделей

---

**Structurizr Utils** - комплексное решение для обеспечения качества архитектурных моделей и интеграции с внешними системами в рамках платформы Structurizr.