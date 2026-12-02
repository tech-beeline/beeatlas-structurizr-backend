"""Публикация связей продукта с технологиями TechRadar."""

import logging
from typing import Any, Dict

from src_fitness_functions.api.techradar_cache import get_cached_techradar_catalog
from src_fitness_functions.sdk.technology_utils import build_tech_workspace_context
from structurizr_utils.models.models_product import post_product_tech_relation

logger = logging.getLogger(__name__)


def publish_product_tech_relations(data: Dict[str, Any], cmdb: str) -> None:
    """Публикует связи продукта с технологиями, найденными в его контейнерах.

    Сопоставление сохранено прежним: токен технологии из workspace ищется в
    ``tech_container_map`` (ключи — токены в нижнем регистре), затем для каждой
    технологии TechRadar с таким label отправляется связь.
    """
    logger.info("Публикуем связи технологий с приложением")

    ctx = build_tech_workspace_context(data, cmdb)
    techs, _ = get_cached_techradar_catalog()
    if not techs:
        logger.warning("TechRadar недоступен или пуст — связи технологий не публикуются")
        return

    for tech in techs:
        tech_label = str(tech.get("label", "") or "").lower().lstrip().rstrip()
        if tech_label in ctx.tech_container_map:
            logger.info(
                "Публикуем связь %s с %s id %s",
                cmdb,
                tech_label,
                tech.get("id"),
            )
            post_product_tech_relation(cmdb=cmdb, techId=tech["id"])
