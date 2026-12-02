"""Публикация API-контейнеров и интерфейсов в BeeAtlas и Sparx."""

import logging
from typing import Optional

import requests

from src_fitness_functions.sdk.api_utils import (
    ContainerWork,
    InterfaceWork,
    SystemWork,
)
from structurizr_utils.models.model_beeatlas import (
    Container,
    Interface,
    Method,
    System,
)
from structurizr_utils.models.model_capability import CapabilityClient
from structurizr_utils.models.models_product import (
    InterfaceDTO,
    MethodDTO,
    ProductRelationNewDTO,
    ProductRelationsNewRequestDTO,
    SLADTO,
    put_product_relations,
)

logger = logging.getLogger(__name__)


def _build_interface(work: InterfaceWork) -> Interface:
    methods = [
        Method(
            name=method.name or "",
            description=method.description,
            implements=method.implements,
            rps=method.rps,
            latency=method.latency,
            error_rate=method.error_rate,
        )
        for method in work.methods
    ]
    return Interface(
        code=work.code,
        name=work.name,
        description=work.description,
        version=work.version,
        status=work.status,
        protocol=work.protocol,
        implements=work.implements,
        specification=work.specification,
        methods=methods,
    )


def _build_container(work: ContainerWork) -> Container:
    return Container(
        code=work.code,
        name=work.name,
        description=work.description,
        version=work.version,
        interfaces=[_build_interface(i) for i in work.interfaces],
    )


def build_beeatlas_system(work: SystemWork) -> System:
    """Маппинг результата обхода нового SDK в модель публикации BeeAtlas/Sparx."""
    containers: Optional[list] = None
    if work.containers is not None:
        containers = [_build_container(c) for c in work.containers]

    return System(
        code=work.code,
        name=work.name,
        description=work.description,
        version=work.version,
        author=work.author,
        status=work.status,
        containers=containers,
    )


def _process_code(code: Optional[str]) -> str:
    if code is None:
        return ""
    if "." in code:
        return code.split(".")[0]
    return code


def publish_system_relations(cmdb: str, system: System, from_on_premises: bool) -> None:
    logger.info("# Publishing system relations")

    product_relations = []
    logger.debug("# System containers %s", system.containers)

    # Раньше при containers=None публикация падала до запроса; сохраняем
    # отсутствие side effects, но пропускаем шаг явно.
    if system.containers is None:
        logger.warning("# Skipping relations - containers are not defined")
        return

    if system.containers:
        logger.info("# System containers length %s", len(system.containers))

        for container in system.containers:
            interfaces = []
            if container.interfaces:
                for interface in container.interfaces:
                    methods = []
                    if interface.methods:
                        for method in interface.methods:
                            sla = SLADTO(
                                error_rate=method.error_rate,
                                latency=method.latency,
                                rps=method.rps,
                            )
                            method_dto = MethodDTO(
                                capabilityCode=method.implements or "",
                                description=method.description or "",
                                name=method.name or "",
                                parameters=[],
                                returnType="",
                                sla=sla,
                                type="",
                            )
                            methods.append(method_dto)

                    interface_sla = SLADTO(error_rate=None, latency=None, rps=None)
                    logger.debug(
                        "interface %s -> %s", interface.code, _process_code(interface.code)
                    )
                    interface_dto = InterfaceDTO(
                        capabilityCode=interface.implements or "",
                        code=_process_code(interface.code),
                        methods=methods,
                        name=interface.name or "",
                        protocol=interface.protocol or "",
                        sla=interface_sla,
                        specification=interface.specification or "",
                        version=interface.version or "",
                    )
                    interfaces.append(interface_dto)

            relation_dto = ProductRelationNewDTO(
                code=_process_code(container.code),
                interfaces=interfaces,
                name=container.name or "",
                version=container.version or "",
            )
            product_relations.append(relation_dto)

    product_relations_request = ProductRelationsNewRequestDTO(relations=product_relations)
    logger.debug("# Product relations request %s", product_relations_request)
    put_product_relations(
        cmdb=cmdb, relations=product_relations_request, from_on_premises=from_on_premises
    )


def publish_system(cmdb: str, system: System, backend_url: str) -> None:
    logger.info("# Publishing system")

    if system.containers is None:
        logger.warning(" # Skipping - empty containers")
        return

    url = backend_url + "/api/v4/systems/" + system.code
    headers = {"content-type": "application/json", "accept": "application/json"}
    json_request = system.model_dump_json()
    logger.info("# url %s", url)
    logger.info("#  %s", json_request)
    response = requests.put(
        url, data=json_request.encode("utf-8"), headers=headers, verify=False, timeout=300
    )

    if response.status_code == 200:
        logger.info("\u001b[32m# result %s %s\u001b[37m", response.status_code, response.reason)
    else:
        logger.error(
            "\u001b[31m# result %s %s\u001b[37m", response.status_code, response.reason
        )
        logger.error("\u001b[31m# result %s\u001b[37m", response.text)


def finalize_system(system: System, cmdb: str, product_id: int) -> None:
    """Нормализует коды и capabilities системы перед публикацией (как в ``check_api``)."""
    if system.containers is None:
        return

    for container in system.containers:
        if container.code is None:
            has_interfaces = bool(container.interfaces)
            if has_interfaces:
                container.code = (
                    f"ext_{container.name.lower().replace(' ', '_').replace('   ', '_').replace('.', '_')}."
                    f"{cmdb}"
                )
    system.containers = [
        container for container in system.containers if container.code is not None
    ]

    for container in system.containers:
        if container.interfaces is not None:
            for interface in container.interfaces:
                if interface.code is None:
                    interface.code = (
                        f"ext_{interface.name.lower().replace(' ', '_').replace('   ', '_').replace('.', '_')}."
                        f"{container.code}"
                    )

    try:
        client = CapabilityClient()
        responsibility = client.get_tech_capability_resp(product_id)
        if responsibility["responsibility"]:
            capability_set = set()
            for cpb in responsibility["responsibility"]:
                capability_set.add(cpb["code"].lower())

            def fix_capability(capability: str) -> Optional[str]:
                if capability.lower() in capability_set:
                    logger.warning("# Found capability %s", capability)
                    return capability
                if f"{cmdb}.{capability}".lower() in capability_set:
                    logger.warning("# Found capability %s", capability)
                    logger.warning("# Correct capability %s -> %s.%s", capability, cmdb, capability)
                    return f"{cmdb}.{capability}"
                logger.warning("# Not found capability %s -> erase from interface", capability)
                return None

            for container in system.containers:
                if container.interfaces is not None:
                    for interface in container.interfaces:
                        if interface.implements is not None:
                            interface.implements = fix_capability(interface.implements)
                        if interface.methods is not None:
                            for method in interface.methods:
                                if method.implements is not None:
                                    method.implements = fix_capability(method.implements)

    except Exception:
        logger.warning("# System has no capabilities defined")
