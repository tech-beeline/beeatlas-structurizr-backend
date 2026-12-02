"""
Утилиты для проверок SQ.01–SQ.02 по JSON workspace Structurizr.

Логика соответствует исторической проверке sequence-диаграмм.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from src_fitness_functions.beeatlas_api import get_beeatlas_api

logger = logging.getLogger(__name__)


def _norm_cmdb(cmdb: str) -> str:
    return str(cmdb or "").lower().strip()


def _system_modified(data: Dict[str, Any], cmdb: str) -> str:
    cmdb_l = _norm_cmdb(cmdb)
    for s in (data.get("model") or {}).get("softwareSystems") or []:
        if str((s.get("properties") or {}).get("cmdb", "")).lower().strip() != cmdb_l:
            continue
        raw = (s.get("properties") or {}).get("modified")
        return str(raw) if raw is not None else ""
    return ""


def _dynamic_view_name(view: Dict[str, Any]) -> str:
    title = str(view.get("title", "") or "").strip()
    if title:
        return title
    description = str(view.get("description", "") or "").strip()
    if description:
        return description
    return str(view.get("key", "") or "").strip()


def _build_element_names(data: Dict[str, Any]) -> Dict[str, str]:
    names: Dict[str, str] = {}
    model = data.get("model") or {}
    for person in model.get("people") or []:
        if isinstance(person, dict) and person.get("id") is not None:
            names[str(person["id"])] = str(person.get("name", "Person"))
    for system in model.get("softwareSystems") or []:
        if not isinstance(system, dict) or system.get("id") is None:
            continue
        sid = str(system["id"])
        names[sid] = str(system.get("name", "System"))
        for container in system.get("containers") or []:
            if not isinstance(container, dict) or container.get("id") is None:
                continue
            cid = str(container["id"])
            names[cid] = str(container.get("name", "Container"))
            for component in container.get("components") or []:
                if isinstance(component, dict) and component.get("id") is not None:
                    names[str(component["id"])] = str(component.get("name", "Component"))
    return names


def _build_relationships_index(data: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    model = data.get("model") or {}
    for person in model.get("people") or []:
        for rel in person.get("relationships") or []:
            if isinstance(rel, dict) and rel.get("id") is not None:
                index[str(rel["id"])] = rel
    for system in model.get("softwareSystems") or []:
        if not isinstance(system, dict):
            continue
        for rel in system.get("relationships") or []:
            if isinstance(rel, dict) and rel.get("id") is not None:
                index[str(rel["id"])] = rel
        for container in system.get("containers") or []:
            if not isinstance(container, dict):
                continue
            for rel in container.get("relationships") or []:
                if isinstance(rel, dict) and rel.get("id") is not None:
                    index[str(rel["id"])] = rel
            for component in container.get("components") or []:
                if not isinstance(component, dict):
                    continue
                for rel in component.get("relationships") or []:
                    if isinstance(rel, dict) and rel.get("id") is not None:
                        index[str(rel["id"])] = rel
    return index


_HTTP_CALL_PATTERN = re.compile(
    r"\b(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS)\s+(\S+)", re.IGNORECASE
)


def _recognized_call(description: str) -> str:
    """Распознанный HTTP-вызов из описания связи: ``МЕТОД ПУТЬ``."""
    match = _HTTP_CALL_PATTERN.search(str(description or ""))
    if match is None:
        return ""
    return f"{match.group(1).upper()} {match.group(2)}"


def _build_element_cmdb(data: Dict[str, Any]) -> Dict[str, str]:
    """Карта ``elementId → cmdb`` для систем, контейнеров и компонентов."""
    mapping: Dict[str, str] = {}
    for system in (data.get("model") or {}).get("softwareSystems") or []:
        if not isinstance(system, dict):
            continue
        cmdb = str((system.get("properties") or {}).get("cmdb", "") or "").strip()
        if not cmdb:
            continue
        system_id = system.get("id")
        if system_id is not None:
            mapping[str(system_id)] = cmdb
        for container in system.get("containers") or []:
            if not isinstance(container, dict):
                continue
            container_id = container.get("id")
            if container_id is not None:
                mapping[str(container_id)] = cmdb
            for component in container.get("components") or []:
                if isinstance(component, dict) and component.get("id") is not None:
                    mapping[str(component["id"])] = cmdb
    return mapping


def _safe_order(rel: Dict[str, Any]) -> int:
    try:
        return int(rel.get("order") or 0)
    except (TypeError, ValueError):
        return 0


def _plantuml_alias(name: str, element_id: str, used: Dict[str, int]) -> str:
    ascii_part = re.sub(r"[^a-zA-Z0-9_]", "_", name.strip())
    if re.search(r"[a-zA-Z0-9]", ascii_part):
        base = ascii_part[:48]
    else:
        base = f"elem_{element_id}"
    if not base[0].isalpha():
        base = f"e_{base}"
    alias = base[:48]
    if alias in used:
        used[alias] += 1
        alias = f"{alias}_{used[alias]}"
    else:
        used[alias] = 0
    return alias


def _escape_plantuml_label(text: str) -> str:
    return str(text or "").replace("\n", " ").replace('"', "'").strip()


def dynamic_view_to_plantuml(
    view: Dict[str, Any],
    *,
    element_names: Dict[str, str],
    relationships_index: Dict[str, Dict[str, Any]],
) -> str:
    """Сценарий dynamic-диаграммы в формате PlantUML sequence."""
    view_name = _dynamic_view_name(view)
    lines: List[str] = ["@startuml", f"title {_escape_plantuml_label(view_name)}"]

    id_to_alias: Dict[str, str] = {}
    used_aliases: Dict[str, int] = {}

    def ensure_participant(element_id: str) -> str:
        eid = str(element_id)
        if eid in id_to_alias:
            return id_to_alias[eid]
        display = _escape_plantuml_label(element_names.get(eid, f"Element {eid}"))
        alias = _plantuml_alias(display, eid, used_aliases)
        id_to_alias[eid] = alias
        lines.append(f'participant "{display}" as {alias}')
        return alias

    for element in view.get("elements") or []:
        if isinstance(element, dict) and element.get("id") is not None:
            ensure_participant(str(element["id"]))

    view_relationships = [
        r for r in (view.get("relationships") or []) if isinstance(r, dict)
    ]
    view_relationships.sort(key=_safe_order)

    for view_rel in view_relationships:
        rel_id = str(view_rel.get("id", "") or "")
        model_rel = relationships_index.get(rel_id, {})
        source_id = str(model_rel.get("sourceId", "") or "")
        dest_id = str(model_rel.get("destinationId", "") or "")
        if not source_id or not dest_id:
            continue
        src_alias = ensure_participant(source_id)
        dst_alias = ensure_participant(dest_id)
        # Конкретное применение связи задаётся на dynamicView; общее описание
        # связи модели C4 здесь не используем (как и в SQ.02).
        description = _escape_plantuml_label(
            view_rel.get("description") or ""
        )
        technology = _escape_plantuml_label(str(model_rel.get("technology", "") or ""))
        label = description
        if technology:
            label = f"{description} [{technology}]" if description else f"[{technology}]"
        if not label:
            label = rel_id
        arrow = "-->>" if view_rel.get("response") else "->>"
        lines.append(f"{src_alias} {arrow} {dst_alias}: {label}")

    lines.append("@enduml")
    return "\n".join(lines)


def _sq01_summary_row(
    *,
    code: str,
    name: str,
    system_modified: str,
    status: str,
    check: bool,
) -> Dict[str, Any]:
    return {
        "code": code,
        "name": name,
        "status": status,
        "check": check,
    }


def validate_format_with_http_request(text: str) -> bool:
    pattern = r"[\s\S]*(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS) .*$"
    return bool(re.match(pattern, str(text or "")))


def _load_tc_catalog(cmdb: str) -> Optional[List[str]]:
    """
    Каталог TC продукта: карточка продукта по alias → числовой ``id`` →
    ``responsibility`` из Capability API.

    Привязка TC к контейнерам (интерфейсы/операции Products API) не
    используется. ``None`` — каталог получить не удалось.
    """
    api = get_beeatlas_api()
    product = api.fetch_product_by_code(cmdb)
    if not isinstance(product, dict):
        return None
    try:
        product_id = int(product.get("id"))
    except (TypeError, ValueError):
        return None
    if product_id <= 0:
        return None

    rows = api.fetch_capability_responsibility(product_id)
    return [
        str(row.get("code"))
        for row in rows
        if isinstance(row, dict) and row.get("code")
    ]


def _tc_catalog_index(
    cmdb: str, catalog: Sequence[str]
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Индексы для сверки ``key`` dynamicView с кодами TC из API.

    ``exact`` — код TC ровно как в API (в нижнем регистре). ``short`` —
    дополнительный alias без префикса продукта, но только если сам код API
    этот префикс содержит. Поэтому dynamicView может опустить префикс
    (``MOBILEAPP.0013`` → ``0013``), но не добавить его к коду без префикса.
    """
    exact: Dict[str, str] = {}
    short: Dict[str, str] = {}
    cmdb_l = _norm_cmdb(cmdb)
    prefix = f"{cmdb_l}." if cmdb_l else ""
    for raw_code in catalog:
        code = str(raw_code or "")
        if not code.strip():
            continue
        code_l = code.strip().lower()
        exact.setdefault(code_l, code)
        if prefix and code_l.startswith(prefix):
            short.setdefault(code_l[len(prefix):], code)
    return exact, short


def _match_view_tc(
    index: Tuple[Dict[str, str], Dict[str, str]],
    cmdb: str,
    view_key: str,
) -> str:
    """Код TC из API для ``key`` диаграммы или пустая строка.

    Допускаются только точный код API и код без префикса продукта:
    ``MOBILEAPP.0013`` и ``0013``. Добавлять префикс к коду API, в котором
    его нет, нельзя.
    """
    raw = str(view_key or "").strip().lower()
    if not raw:
        return ""
    exact, short = index
    if raw in exact:
        return exact[raw]
    cmdb_l = _norm_cmdb(cmdb)
    prefix = f"{cmdb_l}." if cmdb_l else ""
    if prefix and raw.startswith(prefix):
        return short.get(raw[len(prefix):], "")
    return short.get(raw, "")


def _catalog_problem_row(
    code: str, cmdb: str, catalog: Optional[Sequence[str]]
) -> Dict[str, Any]:
    if catalog is None:
        name = f"Не удалось получить каталог TC продукта ({cmdb})"
    else:
        name = "Нет определенных capability"
    return {
        "code": code,
        "name": name,
        "status": "FAIL",
        "check": False,
    }


def analyze_sq01_workspace(
    data: Dict[str, Any],
    cmdb: str,
    *,
    tc_catalog: Optional[Sequence[str]] = None,
) -> Tuple[bool, List[Dict[str, Any]]]:
    """
    SQ.01: у каждой TC из каталога продукта есть ``dynamicView``.

    Каталог TC берётся из Capability API (``responsibility``), а не из привязки
    TC к контейнерам. Диаграмма сопоставляется по ``key``: точный код API
    или код без префикса продукта. В деталях ``code`` — всегда код из API.
    ``tc_catalog`` позволяет передать каталог явно (тесты).
    """
    if tc_catalog is None:
        tc_catalog = _load_tc_catalog(cmdb)
    if not tc_catalog:
        return False, [_catalog_problem_row("SQ.01", cmdb, tc_catalog)]

    index = _tc_catalog_index(cmdb, tc_catalog)
    remaining: Dict[str, str] = {}
    for raw_code in tc_catalog:
        code = str(raw_code or "")
        if code.strip():
            remaining.setdefault(code, code)

    element_names = _build_element_names(data)
    relationships_index = _build_relationships_index(data)

    ok_rows: List[Dict[str, Any]] = []
    for view in (data.get("views") or {}).get("dynamicViews") or []:
        key = str(view.get("key", "") or "").strip()
        if not key:
            continue
        tc_code = _match_view_tc(index, cmdb, key)
        if not tc_code or tc_code not in remaining:
            continue
        remaining.pop(tc_code, None)
        ok_rows.append(
            {
                "code": tc_code,
                "name": _dynamic_view_name(view),
                "status": "OK",
                "check": True,
                "plantUML": dynamic_view_to_plantuml(
                    view,
                    element_names=element_names,
                    relationships_index=relationships_index,
                ),
            }
        )

    fail_rows: List[Dict[str, Any]] = [
        {"code": code, "status": "FAIL", "check": False}
        for code in remaining
    ]

    sq01_ok = len(fail_rows) == 0 and len(ok_rows) > 0
    return sq01_ok, ok_rows + fail_rows


def analyze_sq02_workspace(
    data: Dict[str, Any],
    cmdb: str,
    *,
    tc_catalog: Optional[Sequence[str]] = None,
) -> Tuple[bool, List[Dict[str, Any]]]:
    """
    SQ.02: на sequence-диаграммах TC все связи содержат HTTP-метод в ``description``.

    Анализируются dynamicViews, чей ``key`` сопоставлен с TC из каталога
    продукта (Capability API, ``responsibility``); привязка TC к контейнерам не
    используется. ``key`` может быть с префиксом продукта (``MOBILEAPP.0013``)
    или без него (``0013``); ``code`` в деталях — всегда код из API.
    Для dynamicView, которым не нашлось TC в каталоге,
    добавляется успешная строка с пустым ``code``, ``step = 0`` и пояснением в
    ``name``. Фильтр по технологии (REST/HTTP/SOAP/…) намеренно не
    применяется — это ответственность отдельных проверок технологий.
    ``tc_catalog`` позволяет передать каталог явно (тесты).
    """
    if tc_catalog is None:
        tc_catalog = _load_tc_catalog(cmdb)
    if not tc_catalog:
        return True, [
            {
                "code": "SQ.02",
                "name": (
                    f"Не удалось получить каталог TC продукта ({cmdb})"
                    if tc_catalog is None
                    else "Нет реализованных TC для проверки HTTP-запросов"
                ),
                "status": "OK",
                "check": True,
            }
        ]

    index = _tc_catalog_index(cmdb, tc_catalog)
    relationships_index = _build_relationships_index(data)
    element_cmdb = _build_element_cmdb(data)

    ok_rows: List[Dict[str, Any]] = []
    fail_rows: List[Dict[str, Any]] = []
    seen_tc: set = set()

    for view in (data.get("views") or {}).get("dynamicViews") or []:
        key = str(view.get("key", "") or "").strip()
        if not key:
            continue
        tc_code = _match_view_tc(index, cmdb, key)
        if not tc_code:
            view_name = _dynamic_view_name(view) or key
            ok_rows.append(
                {
                    "code": "",
                    "step": 0,
                    "call": "",
                    "caller_cmdb": "",
                    "callee_cmdb": "",
                    "name": (
                        "Отсутствует TC для dynamicView с кодом "
                        f'"{key}" и именем "{view_name}"'
                    ),
                    "status": "OK",
                    "check": True,
                }
            )
            continue
        if tc_code in seen_tc:
            continue
        seen_tc.add(tc_code)

        view_relationships = [
            rel
            for rel in view.get("relationships") or []
            if isinstance(rel, dict)
        ]
        # Стабильная сортировка: связи без order сохраняют исходный порядок.
        view_relationships.sort(key=_safe_order)
        for position, rel in enumerate(view_relationships, start=1):
            rel_id = str(rel.get("id", "") or "")
            model_rel = relationships_index.get(rel_id, {})
            # В C4 у связи в модели — общее название, а конкретное применение
            # (и HTTP-вызов) задаётся на dynamicView. Берём только view.
            description = str(rel.get("description") or "")

            step = _safe_order(rel) or position
            recognized = _recognized_call(description)
            row = {
                "code": tc_code,
                "step": step,
                "call": recognized,
                "caller_cmdb": element_cmdb.get(
                    str(model_rel.get("sourceId", "") or ""), ""
                ),
                "callee_cmdb": element_cmdb.get(
                    str(model_rel.get("destinationId", "") or ""), ""
                ),
                "name": description,
            }
            if recognized:
                ok_rows.append({**row, "status": "OK", "check": True})
            else:
                fail_rows.append({**row, "status": "FAIL", "check": False})

    if not seen_tc and not ok_rows:
        return True, [
            {
                "code": "SQ.02",
                "name": "Нет реализованных TC для проверки HTTP-запросов",
                "status": "OK",
                "check": True,
            }
        ]

    sq02_ok = len(fail_rows) == 0
    if not ok_rows and not fail_rows:
        return True, [
            {
                "code": "SQ.02",
                "name": "Нет вызовов на sequence-диаграммах TC",
                "status": "OK",
                "check": True,
            }
        ]
    return sq02_ok, ok_rows + fail_rows
