import json
import logging
import os
import re
from typing import List
from urllib.parse import urlparse

import requests
import yaml
from zeep import Client
from zeep.transports import Transport

from structurizr_utils.models.model_beeatlas import Method

logger = logging.getLogger(__name__)


class ApiLoader:
    """
    Класс для загрузки и парсинга API спецификаций различных форматов.

    Поддерживаемые форматы:
    - REST API (Swagger/OpenAPI JSON/YAML)
    - gRPC (Protocol Buffers)
    - SOAP (WSDL)
    """

    def __init__(self) -> None:
        """Инициализация загрузчика API."""
        self.is_local: bool = False

    def download_swagger(self, url: str) -> str:
        """
        Загружает API спецификацию из различных источников.

        Args:
            url: URL или путь к файлу спецификации

        Returns:
            str: Содержимое спецификации или пустая строка при ошибке
        """
        try:
            parsed_uri = urlparse(url)

            if parsed_uri.scheme == 'file':
                logger.info(f'Загрузка swagger из файла: {parsed_uri.netloc}')
                with open(parsed_uri.netloc, 'r', encoding='utf-8') as f:
                    result = f.read()
                    self.is_local = True
                    return result

            elif parsed_uri.scheme in ['http', 'https']:
                logger.info(f'Загрузка swagger из URL: {url}')
                headers = {'PRIVATE-TOKEN': 'PRIVATE-TOKEN'}
                response = requests.get(url, headers=headers, verify=False, timeout=5)

                if response.status_code == 200:
                    logger.debug(f'Успешно загружена спецификация: {response.status_code}')
                    return response.text
                else:
                    logger.warning(f'Ошибка загрузки спецификации: {response.status_code} {response.reason}')
                    logger.warning(f'Детали ошибки: {response.text}')
                return ""

            elif os.path.exists(url):
                logger.info(f'Загрузка swagger из локального файла: {url}')
                with open(url, 'r', encoding='utf-8') as file:
                    result = file.read()
                    self.is_local = True
                    return result
            else:
                logger.warning(f'Файл не найден: {url}')
                self.is_local = True

        except Exception as e:
            logger.error(f"Ошибка при загрузке спецификации: {e}")

        return ""

    def get_api_methods_wsdl(self, file_path: str) -> List[Method]:
        """
        Парсит WSDL файл и извлекает методы SOAP сервисов.

        Args:
            file_path: Путь к WSDL файлу

        Returns:
            List[Method]: Список найденных методов
        """
        result: List[Method] = []
        try:
            transport = Transport(timeout=3)
            client = Client(file_path, transport=transport)

            # Получить список операций
            for service in client.wsdl.services.values():
                for port in service.ports.values():
                    operations = port.binding._operations.values()
                    for operation in operations:
                        method_name = f"{service.name}.{operation.name}"
                        logger.debug(f"Найден WSDL метод: {method_name}")
                        result.append(Method(name=method_name))

        except Exception as e:
            logger.warning(f"Ошибка парсинга WSDL файла {file_path}: {e}")
            parsed_uri = urlparse(file_path)
            if parsed_uri.scheme not in ['http', 'https']:
                self.is_local = True

        return result

    def get_api_methods_proto(self, file_path: str) -> List[Method]:
        result = list()
        data = self.download_swagger(file_path)

        if len(data) == 0:
            logging.error(f"# ERROR: Unable to download proto file {file_path}")
            return result
        try:
            services = re.findall(r'service\s+(\w+)\s*{([^}]*)}', data, re.DOTALL)

            for service_name, methods_block in services:
                methods = re.findall(r'rpc\s+(\w+)\s*\(([^)]*)\)\s*returns\s*\(([^)]*)\)', methods_block)
                for method_name, input_type, output_type in methods:
                    logging.debug(f"# Found proto: {method_name} ({input_type} -> {output_type})")
                    result.append(Method(name=f"{service_name}.{method_name}"))
        except Exception as e:
            logging.warning(f"#### ERROR: Unable to parse proto file {file_path}")

        return result

    def get_api_methods_rest(self, file_path: str) -> List[Method]:
        result = list()
        data = self.download_swagger(file_path)

        if len(data) == 0:
            logging.error(f"# ERROR: Unable to download swagger file {file_path}")
            return result

        try:
            # Попытка десериализации как JSON
            data = json.loads(data)
            logging.info("# Файл является JSON.")
            paths = data.get('paths', {})

            for path, methods in paths.items():
                for method, details in methods.items():
                    # Добавляем endpoint в формате METHOD PATH
                    logging.debug(f'# Found endpoint:  {method.upper()} {path}')
                    result.append(Method(name=f"{method.upper()} {path}"))
            return result
        except json.JSONDecodeError:
            logging.warning(f"# ERROR: Unable to parse json file {file_path}")

        try:
            api_spec = yaml.safe_load(data)
            logging.info("# Файл является YAML.")
            paths = api_spec.get('paths', {})
            for path, methods in paths.items():
                for method, details in methods.items():
                    logging.debug(f'# Found endpoint {method.upper()} {path}')
                    result.append(Method(name=f"{method.upper()} {path}"))
            return result
        except Exception as e:
            logging.warning(f"# ERROR: Unable to parse yaml file {file_path}")

        return result

    def get_api_methods(self, file_path: str, type: str) -> List[Method]:
        if type == "rest":
            return self.get_api_methods_rest(file_path=file_path)
        if type == "grpc":
            return self.get_api_methods_proto(file_path=file_path)
        if type == "soap" or type == "wsdl":
            return self.get_api_methods_wsdl(file_path=file_path)
        return list()
