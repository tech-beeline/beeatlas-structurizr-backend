"""Утилиты для проверки ADR.01 по JSON workspace Structurizr."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple


def extract_adr_records(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Возвращает ADR из ``documentation.decisions``.

    Поля: ``code``, ``name``, ``status``, ``content``. Дефолты совпадают с
    ADR.01; ``content`` нужен LLM-проверке ADR.02.
    """
    decisions: List[Dict[str, Any]] = (
        data.get("documentation", {}).get("decisions", []) or []
    )
    records: List[Dict[str, Any]] = []
    for i, adr in enumerate(decisions):
        if not isinstance(adr, dict):
            continue
        adr_id = adr.get("id", f"adr_{i}")
        adr_title = adr.get("title", f"ADR {i + 1}")
        title_str = adr_title.strip() if isinstance(adr_title, str) else str(adr_title)
        content = adr.get("content")
        records.append(
            {
                "code": str(adr_id),
                "name": title_str,
                "status": str(adr.get("status", "")),
                "content": str(content) if content is not None else "",
            }
        )
    return records


def analyze_adr_workspace(data: Dict[str, Any]) -> Tuple[bool, List[Dict[str, Any]]]:
    """Возвращает ``(isCheck, rows)`` для ADR.01.

    Каждая строка: ``code``, ``name``, ``status``, ``check``.
    Логика соответствует ``check_adr`` из старого механизма.
    """
    rows = [
        {
            "code": adr["code"],
            "name": adr["name"],
            "status": adr["status"],
            "check": True,
        }
        for adr in extract_adr_records(data)
    ]
    return len(rows) > 0, rows
