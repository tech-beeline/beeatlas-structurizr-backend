"""PG.01: PostgreSQL в критичных приложениях (критичность 0–3).

Проверка синхронная и не разбирает workspace: и критичность, и технологии
берутся из карточки продукта BeeAtlas
(``GET /product/api/v2/product/{code}/info``).
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

POSTGRES_MARKER = "postgresql"
CRITICALITY_MAX_LEVEL = 3

# Коды и человекочитаемые названия из UI BeeAtlas
# (frontend-arhitect-area/src/features/apps/const.ts).
_CRITICALITY_LEVELS = {
    "cl_0": 0,
    "mc_1": 1,
    "bc_2": 2,
    "bo_3": 3,
    "op_4": 4,
    "0-core": 0,
    "1-mission critical": 1,
    "2-business critical": 2,
    "3-business operation": 3,
    "4-office productivity": 4,
}


def parse_criticality_level(value: Any) -> Optional[int]:
    """Вернуть уровень 0–4 из кода/названия критичности или ``None``."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value <= 4 else None

    text = str(value).strip().lower()
    if not text:
        return None
    if text in _CRITICALITY_LEVELS:
        return _CRITICALITY_LEVELS[text]

    # На случай нестандартного форматирования: ищем одну цифру 0–4.
    match = re.search(r"(?<!\d)([0-4])(?!\d)", text)
    return int(match.group(1)) if match else None


def _fail_row(reason: str) -> Dict[str, Any]:
    return {
        "code": "PG.01",
        "name": reason,
        "status": "FAIL",
        "check": False,
        "technology": "",
    }


def _ok_row(tech: Dict[str, Any]) -> Dict[str, Any]:
    label = str(tech.get("label") or tech.get("name") or "").strip()
    tech_id = tech.get("id")
    return {
        "code": str(tech_id if tech_id is not None else label),
        "name": label,
        "status": "OK",
        "check": True,
        "technology": label,
    }


def analyze_pg_product(
    product: Optional[Dict[str, Any]],
    product_code: str,
) -> Tuple[bool, List[Dict[str, Any]]]:
    """
    Проверить критичность продукта и наличие PostgreSQL в его технологиях.

    ``product`` — ответ ``GET /product/api/v2/product/{code}/info``:
    ``critical`` и ``techProducts[].tech.label``. Возвращает ``(is_check,
    rows)``. ``True`` только если уровень критичности 0–3 и хотя бы одна
    технология содержит ``postgresql`` без учёта регистра.
    """
    if not isinstance(product, dict):
        return False, [
            _fail_row(
                f"Не удалось получить данные продукта {product_code}"
            )
        ]

    critical = product.get("critical")
    level = parse_criticality_level(critical)
    if level is None:
        return False, [
            _fail_row(
                "Не удалось определить критичность приложения: "
                f"значение {critical!r} не распознано"
            )
        ]
    if level > CRITICALITY_MAX_LEVEL:
        return False, [
            _fail_row(
                "Критичность приложения вне диапазона 0–3: "
                f"уровень {level} ({critical})"
            )
        ]

    matches: List[Dict[str, Any]] = []
    seen: set = set()
    for item in product.get("techProducts") or []:
        if not isinstance(item, dict):
            continue
        tech = item.get("tech")
        if not isinstance(tech, dict):
            tech = item
        label = str(tech.get("label") or tech.get("name") or "").strip()
        if POSTGRES_MARKER not in label.lower():
            continue
        key = (str(tech.get("id") or label), label.lower())
        if key in seen:
            continue
        seen.add(key)
        matches.append(tech)

    if not matches:
        return False, [
            _fail_row(
                "В технологиях приложения не найдена PostgreSQL"
            )
        ]

    logger.info(
        "PG.01: code=%s critical=%s, технологий с PostgreSQL: %s",
        product_code,
        critical,
        len(matches),
    )
    return True, [_ok_row(tech) for tech in matches]
