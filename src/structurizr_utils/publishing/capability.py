"""Публикация технических возможностей в BeeAtlas и Sparx."""

import json
import logging
from typing import List

import requests

from structurizr_utils.models.model_beeatlas import TechnicalCapability
from structurizr_utils.models.model_capability import CapabilityClient, PutTechCapabilityDTO

logger = logging.getLogger(__name__)


def build_technical_capabilities(
    found_capabilities: List[object], cmdb: str
) -> List[TechnicalCapability]:
    """Маппинг полных TC из анализатора SDK в модель публикации BeeAtlas/Sparx."""
    result: List[TechnicalCapability] = []
    for cap in found_capabilities:
        author = getattr(cap, "author", "-")
        result.append(
            TechnicalCapability(
                code=cap.code,
                name=cap.name,
                description=cap.description,
                author=author,
                status=getattr(cap, "status", "Approved"),
                parents=cap.parents,
                system={"code": cmdb},
                owner=author,
                version=getattr(cap, "version", "1.0"),
                goal_from=getattr(cap, "goal_from", ""),
                goal_to=getattr(cap, "goal_to", ""),
            )
        )
    return result


def publish_capabilities(cmdb: str, found_capabilities: List[TechnicalCapability]) -> None:
    client = CapabilityClient()

    for cap in found_capabilities:
        try:
            dto = PutTechCapabilityDTO()
            dto["author"] = cap.author
            dto["code"] = f"{cmdb}.{cap.code}"
            dto["description"] = cap.description
            dto["name"] = cap.name
            dto["owner"] = cap.owner
            dto["status"] = cap.status
            dto["targetSystemCode"] = cmdb

            dto["parents"] = []
            for pi in cap.parents:
                dto["parents"].append(pi["code"])

            logger.info("Публикую TC :[%s]", dto)
            client.put_tech_capability(techCapability=dto, source="structurizr")

        except requests.RequestException as e:
            logger.error("Ошибка HTTP запроса при загрузке capabilities: %s", e)
        except Exception as e:
            logger.error("Ошибка при обработке ответа: %s", e)


def publish_capabilities_sparx(
    cmdb: str, found_capabilities: List[TechnicalCapability], backend_url: str
) -> None:
    """Публикует найденные технические возможности в backend систему Sparx."""
    logger.info("Публикация %s технических возможностей", len(found_capabilities))

    for tc in found_capabilities:
        url = f"{backend_url}/api/v4/tc/{cmdb}.{tc.code}"
        headers = {"content-type": "application/json", "accept": "application/json"}
        request_tc = tc.copy()
        request_tc.code = f"{cmdb}.{tc.code}"
        json_request = json.dumps(request_tc.dict(), ensure_ascii=False, default=str)

        try:
            response = requests.put(
                url,
                data=json_request.encode("utf-8"),
                headers=headers,
                verify=False,
                timeout=30,
            )

            logger.info("URL запроса Sparx: %s", url)
            logger.info("Данные запроса Sparx: %s", json_request)

            if response.status_code == 200:
                logger.info(
                    "Успешно опубликована TC %s: %s %s",
                    tc.code,
                    response.status_code,
                    response.reason,
                )
            else:
                logger.error(
                    "Ошибка публикации TC %s: %s %s",
                    tc.code,
                    response.status_code,
                    response.reason,
                )
                logger.error("Детали ошибки: %s", response.text)

        except requests.RequestException as e:
            logger.error("Ошибка HTTP запроса для TC %s: %s", tc.code, e)
