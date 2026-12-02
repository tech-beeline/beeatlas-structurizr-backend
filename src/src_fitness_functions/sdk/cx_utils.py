"""
Утилиты для проверок CX.01–CX.03 по JSON workspace Structurizr (по **модели**, не по View).

- CX.01 — взаимодействие пользователя с системой: существует Person со связью
  (в любом направлении) к целевой SoftwareSystem или её контейнерам.
- CX.02 — технологии UI: среди контейнеров целевой системы, связанных с Person,
  есть контейнер, в ``technology`` которого встречается label из фиксированного
  списка UI-технологий (``_FRONTEND_LABELS``, источник — export_technology xlsx).
- CX.03 — у приложения есть Customer Journey, построенный на BPMN и не являющийся
  черновиком: продукты и CJ запрашиваются по внешним API (Products + CX), по модели
  workspace проверка не выполняется.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from src_fitness_functions.beeatlas_api import get_beeatlas_api
from src_fitness_functions.sdk.technology_utils import check_tr

logger = logging.getLogger(__name__)

# Источник: export_technology_20260828_072921.xlsx (колонка label; сектора «Языки»
# и «Фреймворки и инструменты»). UI-технологии (включая мобильные UI-языки).
# Статус технологии в TechRadar здесь не учитывается — важно лишь, что технология UI.
_FRONTEND_LABELS: Set[str] = {
    # Языки/разметка (сектор «Языки»)
    "HTML", "CSS", "JavaScript", "TypeScript", "jQuery",
    # Фреймворки и инструменты (сектор «Фреймворки и инструменты»)
    "React", "React Native", "Angular", "Vue", "Next.js", "GatsbyJS",
    "Remix", "Eleventy", "Webpack", "Node.js", "Jest", "devexpress",
    # Мобильные UI-языки (сектор «Языки»)
    "Swift", "Objective-C", "Kotlin",
}

# Словарь для ``check_tr``. Порядок label значения не имеет: ``check_tr`` сам выбирает
# самое длинное совпадение, поэтому «React Native» выигрывает у «React».
_FRONTEND_TR: Dict[str, str] = {label: "adopt" for label in _FRONTEND_LABELS}


@dataclass
class CxWorkspaceContext:
    """Общий контекст разбора модели для проверок CX.01–CX.03."""

    cmdb: str
    system_modified: str = ""
    system_found: bool = False
    ui_persons: List[Dict[str, str]] = field(default_factory=list)          # [{id, name}]
    person_related_containers: List[Dict[str, Any]] = field(default_factory=list)  # [{id, name, technology, has_frontend}]


def _norm_cmdb(cmdb: Any) -> str:
    return str(cmdb or "").lower().strip()


def _system_modified(data: Dict[str, Any], cmdb: str) -> str:
    """``properties.modified`` целевой системы (пустая строка, если не задан)."""
    cmdb_l = _norm_cmdb(cmdb)
    for s in (data.get("model") or {}).get("softwareSystems") or []:
        if _norm_cmdb((s.get("properties") or {}).get("cmdb", "")) != cmdb_l:
            continue
        raw = (s.get("properties") or {}).get("modified")
        return str(raw) if raw is not None else ""
    return ""


def _detail_row(
    code: str,
    name: str,
    system_modified: str,
    *,
    ok: bool,
    **extra: Any,
) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "code": code,
        "name": name,
        "status": "OK" if ok else "FAIL",
        "check": ok,
    }
    row.update(extra)
    return row


def _find_target_system(data: Dict[str, Any], cmdb: str) -> Optional[Dict[str, Any]]:
    """Первая software system с ``properties.cmdb == cmdb`` (без учёта регистра)."""
    cmdb_l = _norm_cmdb(cmdb)
    for system in (data.get("model") or {}).get("softwareSystems") or []:
        if not isinstance(system, dict):
            continue
        if _norm_cmdb((system.get("properties") or {}).get("cmdb", "")) == cmdb_l:
            return system
    return None


def _collect_ui_persons(
    data: Dict[str, Any], system: Dict[str, Any]
) -> List[Dict[str, str]]:
    """
    Person'ы со связью к целевой системе или её контейнерам — в любом направлении:
    person→system/container, system→person, container→person.
    """
    sys_id = str(system.get("id", ""))
    container_ids: Set[str] = {
        str(c.get("id", "")) for c in system.get("containers") or []
        if isinstance(c, dict) and c.get("id")
    }
    target_ids = {sys_id} | container_ids
    ui_persons: List[Dict[str, str]] = []
    for person in (data.get("model") or {}).get("people") or []:
        if not isinstance(person, dict):
            continue
        pid = str(person.get("id", ""))
        if not pid:
            continue
        is_ui = False
        # person -> system/container
        for rel in person.get("relationships") or []:
            if isinstance(rel, dict) and str(rel.get("destinationId", "")) in target_ids:
                is_ui = True
                break
        # system -> person
        if not is_ui:
            for rel in system.get("relationships") or []:
                if isinstance(rel, dict) and str(rel.get("destinationId", "")) == pid:
                    is_ui = True
                    break
        # container -> person
        if not is_ui:
            for c in system.get("containers") or []:
                if not isinstance(c, dict):
                    continue
                for rel in c.get("relationships") or []:
                    if isinstance(rel, dict) and str(rel.get("destinationId", "")) == pid:
                        is_ui = True
                        break
                if is_ui:
                    break
        if is_ui:
            ui_persons.append({"id": pid, "name": str(person.get("name", "") or "")})
    return ui_persons


def _container_has_frontend_tech(technology: str) -> bool:
    """Токенизация ``technology`` и совпадение с label из ``_FRONTEND_LABELS`` (как ``check_tr``)."""
    tr = check_tr(_FRONTEND_TR, technology)
    return len(tr.radar) > 0


def _person_related_containers(
    data: Dict[str, Any],
    system: Dict[str, Any],
    ui_person_ids: Set[str],
) -> List[Dict[str, Any]]:
    """Контейнеры целевой системы, связанные с UI-Person (container→person или person→container)."""
    person_rels: Dict[str, Set[str]] = {}
    for person in (data.get("model") or {}).get("people") or []:
        if not isinstance(person, dict):
            continue
        pid = str(person.get("id", ""))
        if pid not in ui_person_ids:
            continue
        person_rels[pid] = {
            str(r.get("destinationId", ""))
            for r in person.get("relationships") or []
            if isinstance(r, dict)
        }

    rows: List[Dict[str, Any]] = []
    for c in system.get("containers") or []:
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id", ""))
        if not cid:
            continue
        related = False
        # container -> person
        for rel in c.get("relationships") or []:
            if isinstance(rel, dict) and str(rel.get("destinationId", "")) in ui_person_ids:
                related = True
                break
        # person -> container
        if not related:
            for destinations in person_rels.values():
                if cid in destinations:
                    related = True
                    break
        if related:
            technology = str(c.get("technology", "") or "")
            rows.append({
                "id": cid,
                "name": str(c.get("name", "") or ""),
                "technology": technology,
                "has_frontend": _container_has_frontend_tech(technology),
            })
    return rows


def build_cx_context(data: Dict[str, Any], cmdb: str) -> CxWorkspaceContext:
    """Разбор модели для проверок CX.01–CX.02 (без TechRadar и без views)."""
    ctx = CxWorkspaceContext(cmdb=cmdb, system_modified=_system_modified(data, cmdb))
    system = _find_target_system(data, cmdb)
    if system is None:
        return ctx
    ctx.system_found = True
    ctx.ui_persons = _collect_ui_persons(data, system)
    ui_person_ids = {p["id"] for p in ctx.ui_persons}
    ctx.person_related_containers = _person_related_containers(data, system, ui_person_ids)
    return ctx


def analyze_cx01_workspace(data: Dict[str, Any], cmdb: str) -> Tuple[bool, List[Dict[str, Any]]]:
    """CX.01 — взаимодействие пользователя с системой: есть UI-Person."""
    ctx = build_cx_context(data, cmdb)
    if not ctx.system_found:
        return False, [
            _detail_row("CX.01", "Система не найдена по productCode (cmdb)", ctx.system_modified, ok=False)
        ]
    if not ctx.ui_persons:
        return False, [
            _detail_row(
                "CX.01",
                "Нет персон со связью с системой или её контейнерами",
                ctx.system_modified,
                ok=False,
            )
        ]
    rows = [_detail_row(p["id"], p["name"], ctx.system_modified, ok=True) for p in ctx.ui_persons]
    return True, rows


def analyze_cx02_workspace(data: Dict[str, Any], cmdb: str) -> Tuple[bool, List[Dict[str, Any]]]:
    """CX.02 — технологии UI: person-related контейнер с label из списка UI-технологий."""
    ctx = build_cx_context(data, cmdb)
    if not ctx.system_found:
        return False, [
            _detail_row("CX.02", "Система не найдена по productCode (cmdb)", ctx.system_modified, ok=False)
        ]
    if not ctx.person_related_containers:
        return True, [
            _detail_row(
                "CX.02",
                "Нет контейнеров, связанных с Person — проверка не требовалась",
                ctx.system_modified,
                ok=True,
            )
        ]
    ok_rows = [
        _detail_row(
            c["id"], c["name"], ctx.system_modified, ok=True, technology=c["technology"]
        )
        for c in ctx.person_related_containers
        if c["has_frontend"]
    ]
    if not ok_rows:
        return False, [
            _detail_row(
                "CX.02",
                "Нет контейнера, связанного с Person, с технологиями UI",
                ctx.system_modified,
                ok=False,
            )
        ]
    return True, ok_rows


def _as_bool(value: Any) -> bool:
    """Приведение значения из ответа CX API к ``bool`` (``draft``/``bpmn`` — boolean)."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


def _cj_publication_status(cj: Dict[str, Any]) -> str:
    """Статус CJ по полю ``draft``: «Черновик» / «Опубликован» (пусто — если поля нет)."""
    draft = cj.get("draft")
    if draft is None:
        return ""
    return "Черновик" if _as_bool(draft) else "Опубликован"


def _cj_origin_type(cj: Dict[str, Any]) -> str:
    """Тип CJ по полю ``bpmn``: «BPMN» / «BeeAtlas» (пусто — если поля нет)."""
    bpmn = cj.get("bpmn")
    if bpmn is None:
        return ""
    return "BPMN" if _as_bool(bpmn) else "BeeAtlas"


def analyze_cx03(product_code: str) -> Tuple[bool, List[Dict[str, Any]]]:
    """
    CX.03 — у приложения есть CJ, построенный на BPMN и не являющийся черновиком.

    Проверка выполняется по внешним API (не по модели workspace):

    1. ``GET /product/api/v1/product/{code}`` — карточка продукта, из неё берётся
       числовой ``id`` (``fetch_product_by_code``);
    2. ``GET /cx/api/cx/v1/product/cj?idProduct={id}&sample=ALL`` — список CJ
       продукта (``fetch_product_cj``).

    Успех — если есть хотя бы один CJ, построенный на BPMN (``bpmn``) и не
    являющийся черновиком (``draft``). В ``details`` по строке на **каждый**
    найденный CJ: ``code`` — ``uniqueIdent``, ``date`` — ``lastModifiedDate``
    (или ``createdDate``), ``publicationStatus`` — «Опубликован»/«Черновик»
    (``draft``), ``journeyType`` — «BPMN»/«BeeAtlas» (``bpmn``); ``check`` строки
    показывает, подходит ли этот CJ (BPMN и не черновик).

    Отсутствующее поле ``bpmn`` подходящим не делает (нужно явное ``true``),
    отсутствующий ``draft`` черновиком не считается.
    """
    api = get_beeatlas_api()

    product = api.fetch_product_by_code(product_code)
    if not product:
        return False, [
            _detail_row(
                "CX.03",
                f"Продукт не найден по productCode ({product_code})",
                "",
                ok=False,
            )
        ]

    cj_list = api.fetch_product_cj(product.get("id"))
    if not cj_list:
        return False, [
            _detail_row(
                "CX.03",
                "У приложения нет описанных Customer Journey в BeeAtlas",
                "",
                ok=False,
            )
        ]

    rows: List[Dict[str, Any]] = []
    has_suitable = False
    for cj in cj_list:
        code = str(cj.get("uniqueIdent") or cj.get("id") or "")
        name = str(cj.get("name") or "")
        date = str(cj.get("lastModifiedDate") or cj.get("createdDate") or "")
        # CJ засчитывается, если он построен на BPMN и не является черновиком.
        suitable = _as_bool(cj.get("bpmn")) and not _as_bool(cj.get("draft"))
        has_suitable = has_suitable or suitable
        rows.append(
            _detail_row(
                code,
                name,
                date,
                ok=suitable,
                publicationStatus=_cj_publication_status(cj),
                journeyType=_cj_origin_type(cj),
            )
        )
    return has_suitable, rows



