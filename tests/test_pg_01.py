"""Тесты PG.01: критичность 0–3 и PostgreSQL по карточке продукта."""

from __future__ import annotations

import inspect
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from src_fitness_functions.beeatlas_api import BeeAtlasAPI
from src_fitness_functions.sdk.pg_utils import (
    analyze_pg_product,
    parse_criticality_level,
)


PRODUCT_INFO = {
    "alias": "FDMSHOWCASEAPP",
    "critical": "BC_2",
    "techProducts": [
        {
            "id": 1,
            "techId": 10,
            "tech": {"id": 10, "label": "PostgreSQL 15"},
        },
        {
            "id": 2,
            "techId": 11,
            "tech": {"id": 11, "label": "Java 21"},
        },
    ],
}


class FakeApi:
    def __init__(self, product):
        self.product = product

    def fetch_product_info_v2(self, code):
        return self.product


class FakeHTTP:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def get(self, path, params=None, **kwargs):
        self.calls.append((path, params))
        return self.response


def _post(client: TestClient, call_id=None):
    return client.post(
        "/api/v1/ff/pg01",
        json={
            "callId": call_id or str(uuid4()),
            "productCode": "FDMSHOWCASEAPP",
        },
    )


def _patch(monkeypatch, product):
    from src_fitness_functions.api import ff_pg_01

    monkeypatch.setattr(
        ff_pg_01, "get_beeatlas_api", lambda: FakeApi(product)
    )


@pytest.mark.parametrize(
    ("value", "level"),
    [
        ("CL_0", 0),
        ("MC_1", 1),
        ("BC_2", 2),
        ("BO_3", 3),
        ("OP_4", 4),
        ("0-Core", 0),
        ("3-Business Operation", 3),
        (2, 2),
        ("unknown", None),
        (None, None),
    ],
)
def test_parse_criticality_level(value, level):
    assert parse_criticality_level(value) is level


def test_fetch_product_info_v2_path():
    fake = FakeHTTP(response=PRODUCT_INFO)
    api = BeeAtlasAPI(
        gateway_url="https://gateway.test", api_key="k", api_secret="s"
    )
    api._http = fake

    assert api.fetch_product_info_v2("CMDB") == PRODUCT_INFO
    assert fake.calls == [("/product/api/v2/product/CMDB/info", None)]


def test_no_doc_id_needed(client: TestClient, monkeypatch):
    call_id = str(uuid4())
    _patch(monkeypatch, PRODUCT_INFO)

    response = _post(client, call_id=call_id)

    assert response.status_code == 200, response.text
    assert response.json()["callId"] == call_id


def test_true_when_critical_and_postgres_found(client: TestClient, monkeypatch):
    _patch(monkeypatch, PRODUCT_INFO)

    body = _post(client).json()

    assert body["isCheck"] is True
    assert body["details"] == [
        {
            "code": "10",
            "name": "PostgreSQL 15",
            "status": "OK",
            "check": True,
            "technology": "PostgreSQL 15",
        }
    ]


def test_postgres_search_is_case_insensitive(client: TestClient, monkeypatch):
    product = {
        "critical": "MC_1",
        "techProducts": [
            {"id": 3, "tech": {"id": 30, "label": "POSTGRESQL 16"}}
        ],
    }
    _patch(monkeypatch, product)

    body = _post(client).json()

    assert body["isCheck"] is True
    assert body["details"][0]["technology"] == "POSTGRESQL 16"


def test_false_when_criticality_out_of_range(client: TestClient, monkeypatch):
    product = dict(PRODUCT_INFO, critical="OP_4")
    _patch(monkeypatch, product)

    body = _post(client).json()

    assert body["isCheck"] is False
    assert body["details"][0]["check"] is False
    assert "вне диапазона 0–3" in body["details"][0]["name"]


def test_false_when_criticality_unknown(client: TestClient, monkeypatch):
    product = dict(PRODUCT_INFO, critical=None)
    _patch(monkeypatch, product)

    body = _post(client).json()

    assert body["isCheck"] is False
    assert "Не удалось определить критичность" in body["details"][0]["name"]


def test_false_when_no_postgres_technology(client: TestClient, monkeypatch):
    product = {
        "critical": "CL_0",
        "techProducts": [
            {"id": 4, "tech": {"id": 40, "label": "Java 21"}}
        ],
    }
    _patch(monkeypatch, product)

    body = _post(client).json()

    assert body["isCheck"] is False
    assert "PostgreSQL" in body["details"][0]["name"]


def test_false_when_product_not_found(client: TestClient, monkeypatch):
    _patch(monkeypatch, None)

    body = _post(client).json()

    assert body["isCheck"] is False
    assert "Не удалось получить данные продукта" in body["details"][0]["name"]


def test_analyze_returns_only_postgres_technologies():
    is_check, rows = analyze_pg_product(PRODUCT_INFO, "FDMSHOWCASEAPP")
    assert is_check is True
    assert len(rows) == 1
    assert rows[0]["code"] == "10"


def test_invalid_call_id_returns_validation_error(client: TestClient):
    response = _post(client, call_id="not-a-uuid")
    assert response.status_code in (400, 422)


def test_openapi_contains_pg01(client: TestClient):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/ff/pg01" in paths


def test_pg01_absent_from_legacy_aggregators():
    from structurizr_utils.publishing import legacy

    source = inspect.getsource(legacy)
    assert "PG.01" not in source
    assert "pg01" not in source.lower()
