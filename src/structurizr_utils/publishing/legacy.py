"""Совместимый агрегатор старых фитнес-функций поверх нового SDK и публикация данных.

``collect_fitness_statuses`` повторяет набор и порядок кодов, которые раньше
возвращал legacy-механизм проверок для ``/local``.
``publish_architecture_data`` выполняет те же записи в BeeAtlas и Sparx, что
раньше делались внутри старых проверок capabilities, технологий и API.
"""

import html
import logging
from typing import Any, Callable, Dict, List, Optional, Tuple

from src_fitness_functions.sdk.adr_utils import analyze_adr_workspace
from src_fitness_functions.sdk.api_utils import analyze_api_workspace, build_api_workspace
from src_fitness_functions.sdk.capability_utils import (
    analyze_cpb01_workspace,
    analyze_cpb02_workspace,
    analyze_cpb03_workspace,
    analyze_cpb04_workspace,
    cpb05_quality_from_db,
    parse_capability_workspace,
)
from src_fitness_functions.sdk.container_utils import analyze_cnt_workspace
from src_fitness_functions.sdk.context_utils import analyze_ctx_workspace
from src_fitness_functions.sdk.deployment_utils import analyze_dep_workspace
from src_fitness_functions.sdk.ea_utils import analyze_ea_workspace
from src_fitness_functions.sdk.git_utils import analyze_git_workspace
from src_fitness_functions.sdk.sequence_utils import (
    analyze_sq01_workspace,
    analyze_sq02_workspace,
)
from src_fitness_functions.sdk.technology_utils import (
    analyze_tech01_workspace,
    analyze_tech02_workspace,
    analyze_tech03_workspace,
    analyze_tech04_workspace,
    analyze_tech05_workspace,
    analyze_tech06_workspace,
)
from src_fitness_functions.api.techradar_cache import get_cached_techradar_catalog
from structurizr_utils.publishing.api import (
    build_beeatlas_system,
    finalize_system,
    publish_system,
    publish_system_relations,
)
from structurizr_utils.publishing.capability import (
    build_technical_capabilities,
    publish_capabilities,
    publish_capabilities_sparx,
)
from structurizr_utils.publishing.technology import publish_product_tech_relations

logger = logging.getLogger(__name__)

# Описания оценок — как в старых check-модулях.
ASSESSMENT_DESCRIPTIONS: Dict[str, str] = {
    "EA.0001": "Приложение имеет выход в интернет",
    "CTX.01": "Создана диаграмма контекста",
    "CTX.02": "Все связи на диаграмме контекста должны быть подписаны",
    "CTX.03": "Все связи на диаграмме контекста должны иметь технологию взаимодействия",
    "CPB.01": "Определены технические возможности продукта",
    "CPB.02": "Для всех внешних интеграций определены TC",
    "CPB.03": "Есть capability в Structurizr",
    "CPB.04": "Позиционирование в ФДМ выполнено корректно",
    "CPB.05": "Качество описания TC продукта в ФДМ соответствует методике",
    "TECH.01": "Все технологии продукта есть в техрадаре",
    "TECH.02": "В продукте нет технологий в статусе HOLD",
    "TECH.03": "У всех контейнеров есть технологии",
    "TECH.04": "Приложение не использует протоколов в статусе hold",
    "TECH.05": "У всех взаимодействий указаны протоколы из техрадара",
    "TECH.06": (
        "Технологии найденные по мониторингу продуктивной среды и Git описаны в архитектуре"
    ),
    "SQ.01": "Для всех technical capability указаны sequence",
    "SQ.02": "Все вызовы содержат HTTP запросы",
    "DEP.01": "Наличие хотя бы одного Deployment Environment",
    "DEP.02": "Наличие хотя бы одной Deployment диаграммы",
    "DEP.03": "Deployment environment соответствует CMDB",
    "CNT.01": "Наличие в модели контейнеров для системы",
    "CNT.02": "Наличие в хотя бы одной диаграммы контейнеров",
    "CNT.03": "Все вызовы между контейнерами имеют технологию",
    "GIT.01": "Наличие в модели git репозитория",
    "ADR.01": "Наличие хотя бы одного ADR",
    "API.01": "У приложения есть опубликованные API",
    "API.02": "Для некоторых методов определен SLA",
    "API.03": "Для всех TC есть спецификация",
}

# Нейтральные положительные формулировки для пройденных проверок.
POSITIVE_DETAILS: Dict[str, str] = {
    "EA.0001": "Приложение имеет выход в интернет",
    "CTX.01": "Контекстные диаграммы найдены в архитектуре",
    "CTX.02": "Связи с описаниями найдены",
    "CTX.03": "Связи с технологиями найдены",
    "CPB.01": "Есть capability в landscape",
    "CPB.02": "Для всех контейнеров, предоставляющих внешние интерфейсы, определены TC",
    "CPB.03": "В Structurizr определены технические возможности с корректными parents",
    "CPB.04": "Позиционирование технических возможностей проведено корректно",
    "CPB.05": "Описание в целом соответствует методике",
    "TECH.01": "Все технологии продукта есть в техрадаре",
    "TECH.02": "Нет технологий в статусе HOLD",
    "TECH.03": "У всех контейнеров есть технологии",
    "TECH.04": "Нет протоколов в статусе HOLD",
    "TECH.05": "Все протоколы из TechRadar",
    "TECH.06": "Технологии мониторинга описаны в архитектуре",
    "SQ.01": "Для всех технических возможностей найдены динамические диаграммы",
    "SQ.02": "Все вызовы содержат HTTP запросы",
    "DEP.01": "Deployment environment найдены",
    "DEP.02": "Deployment диаграммы найдены",
    "DEP.03": "Диаграмма развертывания соответствует CMDB",
    "CNT.01": "Контейнеры найдены в модели",
    "CNT.02": "Контейнерная диаграмма найдена",
    "CNT.03": "Все связи имеют технологии",
    "GIT.01": "У контейнеров есть git репозиторий",
    "ADR.01": "ADR найдены в архитектуре",
    "API.01": "У приложения есть опубликованные API",
    "API.02": "Для некоторых методов определен SLA",
    "API.03": "Для всех TC есть спецификация",
}

NEGATIVE_DETAILS: Dict[str, str] = {
    "EA.0001": "Приложение не имеет выхода в интернет",
    "CTX.01": "Контекстные диаграммы не найдены в архитектуре",
    "CTX.02": "На контекстной диаграмме есть связи, не имеющие названия",
    "CTX.03": "На контекстной диаграмме есть связи, не имеющие технологии",
    "CPB.01": "Нет TC в landscape или parents не являются business capability",
    "CPB.02": "Отсутствуют TC для контейнеров с внешним взаимодействием",
    "CPB.03": "TC не описаны или их parents не являются business capability",
    "CPB.04": "Технические возможности содержат ошибки в позиционировании в ФДМ",
    "CPB.05": "Описание возможностей не соответствует методике",
    "TECH.01": "В продукте есть технологии не из TechRadar",
    "TECH.02": "В продукте есть технологии в статусе HOLD",
    "TECH.03": "Есть контейнеры без технологии",
    "TECH.04": "Приложение использует протоколы в статусе HOLD",
    "TECH.05": "Есть взаимодействия по технологиям не из TechRadar",
    "TECH.06": "Технологии мониторинга не описаны в архитектуре",
    "SQ.01": "Не для всех технических возможностей существуют динамические диаграммы",
    "SQ.02": "Не все вызовы содержат HTTP запросы",
    "DEP.01": "У приложения нет ни одного deployment environment",
    "DEP.02": "У приложения нет ни одной deployment диаграммы",
    "DEP.03": "Диаграмма развертывания не соответствует CMDB",
    "CNT.01": "Система не содержит контейнеров",
    "CNT.02": "Не найдено контейнерной диаграммы",
    "CNT.03": "Есть связи без технологий",
    "GIT.01": "Не у всех контейнеров есть git репозиторий",
    "ADR.01": "ADR не найдены в архитектуре",
    "API.01": "У приложения нет ни одного API с загруженными методами",
    "API.02": "Ни для одного метода не определён SLA (RPS/Latency/Error rate)",
    "API.03": "Есть TC без спецификации",
}


def _safe(label: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Изолирует падение одного анализатора от остальных (аналог safe_execution)."""
    try:
        return fn(*args, **kwargs)
    except Exception:
        logger.exception("Fitness function %s failed", label)
        return None


def _row_value(row: Dict[str, Any]) -> str:
    value = row.get("name")
    if value in (None, ""):
        value = row.get("status")
    return str(value if value is not None else "")


def _build_status(
    code: str,
    is_check: bool,
    rows: List[Dict[str, Any]],
    *,
    result_details: Optional[str] = None,
    assessment_description: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Собирает FitnessStatus-совместимый dict; SKIP-группы отбрасывает."""
    if not rows:
        return None
    if all(str(row.get("status", "")).upper() == "SKIP" for row in rows):
        logger.info("Пропускаем %s: все строки SKIP", code)
        return None

    assessment_objects: List[Dict[str, Any]] = []
    for row in rows:
        assessment_objects.append(
            {
                "isCheck": bool(row.get("check", False)),
                "details": [{str(row.get("code", "")): _row_value(row)}],
            }
        )

    if result_details is None:
        failed = [row for row in rows if not bool(row.get("check", False))]
        if failed:
            items = "".join(
                f"<li>{html.escape(str(row.get('code', '')))} "
                f"{html.escape(_row_value(row))}</li>"
                for row in failed
            )
            result_details = f"{NEGATIVE_DETAILS.get(code, '')}<ol>{items}</ol>"
        else:
            result_details = POSITIVE_DETAILS.get(code, "OK")

    return {
        "code": code,
        "isCheck": bool(is_check),
        "resultDetails": result_details,
        "assessmentDescription": assessment_description
        or ASSESSMENT_DESCRIPTIONS.get(code, code),
        "assessmentObjects": assessment_objects,
    }


def _append_result(
    result: List[Dict[str, Any]],
    code: str,
    outcome: Optional[Tuple[bool, List[Dict[str, Any]]]],
) -> None:
    if outcome is None:
        return
    is_check, rows = outcome
    status = _build_status(code, is_check, rows)
    if status is not None:
        result.append(status)


def collect_fitness_statuses(
    data: Dict[str, Any],
    cmdb: str,
    product_id: int,
    *,
    include_ea: bool = False,
) -> List[Dict[str, Any]]:
    """Совместимый агрегат 28 кодов в прежнем порядке.

    ``EA.0001`` включается только для ``/local`` (``include_ea=True``).
    ``SEC.01``, ``PAT.01``, ``CX.*`` и ``DEP.04`` в агрегат не входят.
    """
    result: List[Dict[str, Any]] = []

    if include_ea:
        _append_result(result, "EA.0001", _safe("EA.0001", analyze_ea_workspace, data, cmdb))

    ctx = _safe("CTX", analyze_ctx_workspace, data, cmdb)
    if ctx is not None:
        ctx01_ok, ctx02_ok, ctx03_ok, rows01, rows02, rows03 = ctx
        _append_result(result, "CTX.01", (ctx01_ok, rows01))
        _append_result(result, "CTX.02", (ctx02_ok, rows02))
        _append_result(result, "CTX.03", (ctx03_ok, rows03))

    capability_analysis = _safe(
        "CPB.parse", parse_capability_workspace, data, cmdb
    )
    capability_analysis_arg = {"analysis": capability_analysis} if capability_analysis else {}
    _append_result(
        result,
        "CPB.01",
        _safe(
            "CPB.01",
            analyze_cpb01_workspace,
            data,
            cmdb,
            product_id=product_id,
        ),
    )
    _append_result(
        result,
        "CPB.02",
        _safe("CPB.02", analyze_cpb02_workspace, data, cmdb, **capability_analysis_arg),
    )
    _append_result(
        result,
        "CPB.03",
        _safe("CPB.03", analyze_cpb03_workspace, data, cmdb, **capability_analysis_arg),
    )
    _append_result(
        result,
        "CPB.04",
        _safe("CPB.04", analyze_cpb04_workspace, data, cmdb, **capability_analysis_arg),
    )

    cpb05 = _safe("CPB.05", cpb05_quality_from_db, cmdb)
    if cpb05 is not None:
        cpb05_ok, cpb05_rows = cpb05
        # Старое поведение: без БД/оценённых TC CPB.05 не выдавался вообще.
        only_unevaluated = len(cpb05_rows) == 1 and "Нет оценённых TC" in str(
            cpb05_rows[0].get("name", "")
        )
        if not only_unevaluated:
            status = _build_status(
                "CPB.05",
                cpb05_ok,
                cpb05_rows,
                result_details=(
                    str(cpb05_rows[0].get("name", "")) if cpb05_rows else None
                ),
                assessment_description=(
                    str(cpb05_rows[0].get("name", "")) if cpb05_rows else None
                ),
            )
            if status is not None:
                result.append(status)

    techs, _ = _safe("TECH.catalog", get_cached_techradar_catalog) or ([], [])
    if techs:
        for code, analyzer in (
            ("TECH.01", analyze_tech01_workspace),
            ("TECH.02", analyze_tech02_workspace),
            ("TECH.03", analyze_tech03_workspace),
            ("TECH.04", analyze_tech04_workspace),
            ("TECH.05", analyze_tech05_workspace),
            ("TECH.06", analyze_tech06_workspace),
        ):
            _append_result(result, code, _safe(code, analyzer, data, cmdb))

    _append_result(result, "SQ.01", _safe("SQ.01", analyze_sq01_workspace, data, cmdb))
    _append_result(result, "SQ.02", _safe("SQ.02", analyze_sq02_workspace, data, cmdb))

    dep = _safe("DEP", analyze_dep_workspace, data, cmdb)
    if dep is not None:
        dep01_ok, dep02_ok, dep03_ok, rows01, rows02, rows03 = dep
        _append_result(result, "DEP.01", (dep01_ok, rows01))
        _append_result(result, "DEP.02", (dep02_ok, rows02))
        _append_result(result, "DEP.03", (dep03_ok, rows03))

    cnt = _safe("CNT", analyze_cnt_workspace, data, cmdb)
    if cnt is not None:
        cnt01_ok, cnt02_ok, cnt03_ok, rows01, rows02, rows03 = cnt
        _append_result(result, "CNT.01", (cnt01_ok, rows01))
        _append_result(result, "CNT.02", (cnt02_ok, rows02))
        _append_result(result, "CNT.03", (cnt03_ok, rows03))

    _append_result(
        result, "GIT.01", _safe("GIT.01", analyze_git_workspace, data, cmdb)
    )
    _append_result(
        result, "ADR.01", _safe("ADR.01", analyze_adr_workspace, data)
    )

    api_analysis = _safe("API", analyze_api_workspace, data, cmdb)
    if api_analysis is not None:
        api01_ok, api02_ok, api03_ok, rows01, rows02, rows03 = api_analysis
        _append_result(result, "API.01", (api01_ok, rows01))
        _append_result(result, "API.02", (api02_ok, rows02))
        _append_result(result, "API.03", (api03_ok, rows03))

    return result


def publish_architecture_data(
    data: Dict[str, Any],
    cmdb: str,
    product_id: int,
    url_sparx: Optional[str],
) -> None:
    """Публикует capabilities, связи технологий и API в BeeAtlas и Sparx.

    Каждый шаг изолирован: падение одного не блокирует остальные.
    """
    capability_analysis = _safe("publish.parse", parse_capability_workspace, data, cmdb)

    if capability_analysis is not None and capability_analysis.full_capabilities:
        try:
            technical_capabilities = build_technical_capabilities(
                capability_analysis.full_capabilities, cmdb
            )
            publish_capabilities(cmdb=cmdb, found_capabilities=technical_capabilities)
            if url_sparx:
                publish_capabilities_sparx(
                    cmdb=cmdb,
                    found_capabilities=technical_capabilities,
                    backend_url=url_sparx,
                )
        except Exception:
            logger.exception("Не удалось опубликовать capabilities для %s", cmdb)

    try:
        publish_product_tech_relations(data, cmdb)
    except Exception:
        logger.exception("Не удалось опубликовать связи технологий для %s", cmdb)

    try:
        work = build_api_workspace(data, cmdb)
        system = build_beeatlas_system(work.system)
        finalize_system(system, cmdb, product_id)
        publish_system_relations(cmdb=cmdb, system=system, from_on_premises=False)
        if url_sparx:
            publish_system(cmdb=cmdb, system=system, backend_url=url_sparx)
    except Exception:
        logger.exception("Не удалось опубликовать API-систему для %s", cmdb)
