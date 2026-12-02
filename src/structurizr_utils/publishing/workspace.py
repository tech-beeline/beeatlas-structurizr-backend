"""Публикация JSON workspace в Structurizr через CLI push."""

import json
import logging
import os
import subprocess
import tempfile
from typing import Any, Dict, Iterator, List, Tuple

from structurizr import url_onpremises_base

logger = logging.getLogger(__name__)

# JSON-формат документации Structurizr (https://github.com/structurizr/json и классы
# com.structurizr.documentation.Documentation/DocumentationContent/Section в structurizr-java):
#   content — текст секции. Обязателен: пустой или отсутствующий content роняет CLI
#             (NullPointerException в AbstractDocumentableInspection.findEmbeddedViewKeys);
#   format  — "markdown" или "asciidoc";
#   type    — "section" (для записей об архитектурных решениях — "decision");
#   order   — порядковый номер секции;
#   title   — заголовок секции (в новых версиях structurizr-java — только для чтения).
STUB_DOCUMENTATION_CONTENT = "# Документация по архитектуре\n\nДокументация по архитектуре продукта не заполнена."
STUB_DOCUMENTATION_SECTION: Dict[str, Any] = {
    "title": "Документация по архитектуре",
    "content": STUB_DOCUMENTATION_CONTENT,
    "format": "markdown",
    "type": "section",
    "order": 1,
}
STUB_DECISION_CONTENT = "Содержание архитектурного решения не заполнено."

# Ключи блока `documentation` — по ним блок отличается от одноимённого property.
DOCUMENTATION_BLOCK_KEYS = ("sections", "decisions", "images")
# Допустимые значения `format` (enum com.structurizr.documentation.Format).
DOCUMENTATION_FORMATS = ("markdown", "asciidoc")


def ensure_documentation_section(product_json: dict) -> bool:
    """Добавляет секцию-заглушку в корневой `documentation`, если его нет или он пуст."""
    documentation = product_json.get("documentation")
    if not isinstance(documentation, dict):
        documentation = {}
        product_json["documentation"] = documentation

    sections = documentation.get("sections")
    if isinstance(sections, list) and len(sections) > 0:
        return False

    documentation["sections"] = [dict(STUB_DOCUMENTATION_SECTION)]
    return True


def _repair_documentation_entries(documentation: dict) -> List[str]:
    """Заполняет пустые `content`/`format` в секциях и решениях одного блока документации."""
    fixes: List[str] = []

    sections = documentation.get("sections")
    if isinstance(sections, list):
        for index, section in enumerate(sections):
            if not isinstance(section, dict):
                sections[index] = dict(STUB_DOCUMENTATION_SECTION)
                fixes.append(f"sections[{index}]")
                continue

            content = section.get("content")
            if not isinstance(content, str) or content.strip() == "":
                section["content"] = STUB_DOCUMENTATION_CONTENT
                fixes.append(f"sections[{index}].content")

            if section.get("format") not in DOCUMENTATION_FORMATS:
                section["format"] = "markdown"
                fixes.append(f"sections[{index}].format")

    decisions = documentation.get("decisions")
    if isinstance(decisions, list):
        for index, decision in enumerate(decisions):
            # Решения не подменяем и не создаём — только делаем существующие читаемыми,
            # иначе ADR.01 начнёт считать несуществующие решения
            if not isinstance(decision, dict):
                continue

            content = decision.get("content")
            if not isinstance(content, str) or content.strip() == "":
                decision["content"] = STUB_DECISION_CONTENT
                fixes.append(f"decisions[{index}].content")

            if decision.get("format") not in DOCUMENTATION_FORMATS:
                decision["format"] = "markdown"
                fixes.append(f"decisions[{index}].format")

    return fixes


def _iter_documentation_blocks(node: Any, path: str = "") -> Iterator[Tuple[str, dict]]:
    """Ищет блоки `documentation` во всём workspace JSON."""
    if isinstance(node, dict):
        documentation = node.get("documentation")
        if isinstance(documentation, dict) and (
            len(documentation) == 0 or any(key in documentation for key in DOCUMENTATION_BLOCK_KEYS)
        ):
            yield (f"{path}.documentation" if path else "documentation"), documentation

        for key, value in node.items():
            if key == "documentation":
                continue
            yield from _iter_documentation_blocks(value, f"{path}.{key}" if path else key)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _iter_documentation_blocks(value, f"{path}[{index}]")


def prepare_documentation_for_publish(product_json: dict) -> List[str]:
    """Готовит блоки документации workspace JSON к публикации в Structurizr."""
    fixes: List[str] = []

    if ensure_documentation_section(product_json):
        fixes.append("documentation.sections")

    for path, documentation in _iter_documentation_blocks(product_json):
        fixes.extend(f"{path}.{field}" for field in _repair_documentation_entries(documentation))

    return fixes


def publish_json_workspace(
    cmdb: str,
    workspace_id: int,
    structurizrApiKey: str,
    structurizrApiSecret: str,
    product_json: dict,
) -> bool:
    logger.info("publish_json_workspace: cmdb=%s workspace_id=%s", cmdb, workspace_id)
    logger.info("Publishing JSON workspace for %s", cmdb)

    try:
        # Structurizr CLI падает на секциях документации без content — нормализуем её
        documentation_fixes = prepare_documentation_for_publish(product_json)
        if documentation_fixes:
            logger.info(
                "Documentation was fixed before publishing: %s",
                ", ".join(documentation_fixes),
            )

        # Sanitize the cmdb value to avoid spaces/special chars in filename and shell commands
        safe_cmdb = cmdb.replace(" ", "_").replace("\t", "_")
        filename = tempfile.gettempdir() + f"/workspace_{safe_cmdb}.json"

        logger.info("Writing workspace JSON to %s", filename)

        with open(filename, "w") as f:
            f.write(json.dumps(product_json, ensure_ascii=False))

        logger.info("Executing CLI command for workspace %s", workspace_id)

        # Use subprocess.run with argument list to avoid shell word-splitting on spaces
        command = [
            "/usr/local/structurizr-cli/structurizr.sh",
            "push",
            "-url",
            url_onpremises_base,
            "-id",
            str(workspace_id),
            "-key",
            structurizrApiKey,
            "-secret",
            structurizrApiSecret,
            "-workspace",
            filename,
            "-merge",
            "false",
        ]

        proc = subprocess.run(command, capture_output=True, text=True)
        result = proc.returncode == 0

        if result:
            logger.info("CLI command successful for workspace %s", workspace_id)
        else:
            logger.error(
                "CLI command failed for workspace %s (rc=%s)", workspace_id, proc.returncode
            )
            if proc.stdout:
                logger.error("CLI stdout: %s", proc.stdout.strip())
            if proc.stderr:
                logger.error("CLI stderr: %s", proc.stderr.strip())

        if os.path.exists(filename):
            os.remove(filename)
            logger.info("Temporary file %s removed", filename)

        return result

    except Exception:
        logger.exception("publish_json_workspace failed: cmdb=%s workspace_id=%s", cmdb, workspace_id)
        return False
