"""Отправка результатов фитнес-функций в Sparx и FF Manager (dashboard)."""

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import requests

from structurizr_utils.models.models_product import FitnessFunctionClient

logger = logging.getLogger(__name__)


def post_assessments_to_sparx(
    cmdb: str, result: List[Dict[str, Any]], url_sparx: str
) -> None:
    """Публикует оценки в Sparx: ``POST {url_sparx}/api/v4/systems/{cmdb}/assessments``."""
    if not result or not url_sparx:
        return

    logger.info(
        "Dashboard::Отправляем %s результатов проверок в backend для CMDB: %s",
        len(result),
        cmdb,
    )

    try:
        for f in result:
            gmt_plus_3 = timezone(timedelta(hours=3))
            current_time = datetime.now(gmt_plus_3)
            status = 0
            if not f["isCheck"]:
                status = 404

            assesment_data = {
                "system_code": cmdb,
                "fitness_function_code": f["code"],
                "assessment_date": current_time.strftime("%Y-%m-%d %H:%M:%S %Z"),
                "assessment_description": f["assessmentDescription"],
                "status": status,
                "result_details": f["resultDetails"],
            }
            url = f"{url_sparx}/api/v4/systems/{cmdb}/assessments"
            headers = {"content-type": "application/json", "accept": "application/json"}
            json_request = json.dumps(assesment_data, ensure_ascii=False)
            response = requests.post(
                url,
                data=json_request.encode("utf-8"),
                headers=headers,
                verify=False,
            )

            if response.status_code == 200:
                logger.info(
                    "Результат ff %s отправлен: %s %s",
                    f["code"],
                    response.status_code,
                    response.reason,
                )
            else:
                logger.error("Ошибка при отправке результата в URL: %s", url)
                logger.error("Ответ сервера: %s %s", response.status_code, response.reason)
                logger.error("Текст ответа: %s", response.text)
                logger.error("Тело запроса: %s", json_request)
    except Exception:
        logger.exception("Ошибка отправки оценок в Sparx для %s", cmdb)


def post_results_to_ff_manager(
    cmdb: str, result: List[Dict[str, Any]], pipeline_id: int
) -> None:
    """Публикует результаты в FF Manager с ``source_type="pipeline"``."""
    res: List[Dict[str, Any]] = []
    try:
        ffclient = FitnessFunctionClient()
        logger.info("Posting fitness check to new service %s", cmdb)
        for f in result:
            new_assessment_objects = []
            for assessment_object in f["assessmentObjects"]:
                for detail in assessment_object["details"]:
                    new_details = assessment_object.copy()
                    new_details["details"] = []
                    for key, value in detail.items():
                        new_details["details"].append({"key": "name", "value": key})
                        new_details["details"].append({"key": "value", "value": value})
                    assessment_object = new_details.copy()
                    new_assessment_objects.append(assessment_object)

            res.append(
                {
                    "code": f["code"],
                    "isCheck": f["isCheck"],
                    "assessmentDescription": f["assessmentDescription"],
                    "assessmentObjects": new_assessment_objects,
                    "resultDetails": f["resultDetails"],
                }
            )

        ffclient.post_fitness_functions(
            cmdb=cmdb,
            source_type="pipeline",
            requests=res,
            source_id=pipeline_id,
        )
        logger.info("Результаты отправлены в product backend для CMDB: %s", cmdb)
    except Exception:
        logger.exception("Body: %s", json.dumps(res, ensure_ascii=False))
