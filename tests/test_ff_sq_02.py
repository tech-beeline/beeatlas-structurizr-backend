"""SQ.02: структура деталей — TC, шаг, распознанный вызов, CMDB сторон."""

from __future__ import annotations

from src_fitness_functions.api.ff_sq_02 import Sq02Detail
from src_fitness_functions.sdk.sequence_utils import analyze_sq02_workspace


def _workspace(view_relationships):
    return {
        "model": {
            "properties": {"workspace_cmdb": "CALLER"},
            "softwareSystems": [
                {
                    "id": "1",
                    "name": "Caller",
                    "properties": {"cmdb": "CALLER"},
                    "containers": [
                        {
                            "id": "11",
                            "name": "caller-service",
                            "components": [{"id": "111", "name": "caller-api"}],
                            "relationships": [
                                {
                                    "id": "100",
                                    "sourceId": "11",
                                    "destinationId": "21",
                                    "description": "",
                                    "technology": "REST",
                                },
                                {
                                    "id": "101",
                                    "sourceId": "111",
                                    "destinationId": "211",
                                    "description": "без HTTP-метода",
                                    "technology": "HTTP",
                                },
                            ],
                        }
                    ],
                },
                {
                    "id": "2",
                    "name": "Callee",
                    "properties": {"cmdb": "CALLEE"},
                    "containers": [
                        {
                            "id": "21",
                            "name": "callee-service",
                            "components": [{"id": "211", "name": "callee-api"}],
                        }
                    ],
                },
            ],
        },
        "views": {
            "dynamicViews": [
                {
                    "key": "TC1",
                    "title": "TC 1",
                    "relationships": view_relationships,
                }
            ]
        },
    }



def test_sq02_returns_tc_step_call_and_cmdb_sides():
    data = _workspace(
        [
            {"id": "100", "order": 2, "description": "GET /api/v1/orders"},
            {"id": "101", "order": 1},
        ]
    )

    is_check, rows = analyze_sq02_workspace(data, "CALLER", tc_catalog=["TC1"])

    assert is_check is False
    by_call = {row["call"]: row for row in rows}
    ok = by_call["GET /api/v1/orders"]
    assert ok["code"] == "TC1"
    assert ok["step"] == 2
    assert ok["caller_cmdb"] == "CALLER"
    assert ok["callee_cmdb"] == "CALLEE"
    assert ok["check"] is True
    assert ok["name"] == "GET /api/v1/orders"

    fail = by_call[""]
    assert fail["name"] == ""
    assert fail["code"] == "TC1"
    assert fail["step"] == 1
    assert fail["caller_cmdb"] == "CALLER"
    assert fail["callee_cmdb"] == "CALLEE"
    assert fail["check"] is False


def test_sq02_all_calls_recognized():
    data = _workspace(
        [{"id": "100", "order": 1, "description": "POST /api/v1/orders"}]
    )

    is_check, rows = analyze_sq02_workspace(data, "CALLER", tc_catalog=["TC1"])

    assert is_check is True
    assert len(rows) == 1
    assert rows[0]["call"] == "POST /api/v1/orders"
    assert rows[0]["check"] is True


def test_sq02_uses_view_description_not_model():
    """HTTP-метод ищется в описании связи на dynamicView, а не в модели."""
    data = _workspace([{"id": "100", "order": 1}])
    data["model"]["softwareSystems"][0]["containers"][0]["relationships"][0][
        "description"
    ] = "GET /from-model"

    is_check, rows = analyze_sq02_workspace(data, "CALLER", tc_catalog=["TC1"])

    assert is_check is False
    assert rows[0]["call"] == ""
    assert rows[0]["check"] is False


def test_sq02_includes_soap_and_tuxedo_calls_as_failed():
    data = _workspace(
        [
            {"id": "100", "order": 1, "description": "SOAP SuspendCTN"},
            {
                "id": "101",
                "order": 2,
                "description": "Маршрутизация в Tuxedo-сервис",
            },
        ]
    )

    is_check, rows = analyze_sq02_workspace(data, "CALLER", tc_catalog=["TC1"])

    assert is_check is False
    assert len(rows) == 2
    assert [row["step"] for row in rows] == [1, 2]
    assert all(row["status"] == "FAIL" for row in rows)
    assert all(row["check"] is False for row in rows)
    assert "SOAP SuspendCTN" in rows[0]["name"]
    assert "Tuxedo" in rows[1]["name"]


def test_sq02_checks_non_rest_relationships_too():
    data = _workspace([{"id": "101", "order": 1, "description": "SOAP-вызов"}])
    data["model"]["softwareSystems"][0]["containers"][0]["relationships"][1][
        "technology"
    ] = "SOAP"

    is_check, rows = analyze_sq02_workspace(data, "CALLER", tc_catalog=["TC1"])

    assert is_check is False
    assert len(rows) == 1
    assert rows[0]["status"] == "FAIL"
    assert rows[0]["check"] is False
    assert rows[0]["name"] == "SOAP-вызов"


def test_sq02_step_falls_back_to_position():
    data = _workspace(
        [
            {"id": "100", "description": "GET /first"},
            {"id": "101", "description": "GET /second"},
        ]
    )

    _, rows = analyze_sq02_workspace(data, "CALLER", tc_catalog=["TC1"])

    assert [row["step"] for row in rows] == [1, 2]


def test_sq02_detail_model_accepts_new_fields():
    detail = Sq02Detail(
        code="CALLER.TC1",
        step=3,
        call="PUT /api/v1/order",
        caller_cmdb="CALLER",
        callee_cmdb="CALLEE",
        name="rel-1",
        date="",
        status="OK",
        check=True,
    )
    dumped = detail.model_dump()
    assert dumped["step"] == 3
    assert dumped["call"] == "PUT /api/v1/order"
    assert dumped["caller_cmdb"] == "CALLER"
    assert dumped["callee_cmdb"] == "CALLEE"


def test_sq02_summary_row_uses_defaults():
    detail = Sq02Detail(
        code="SQ.02",
        name="Нет вызовов на sequence-диаграммах TC",
        date="",
        status="OK",
        check=True,
    )
    dumped = detail.model_dump()
    assert dumped["step"] is None
    assert dumped["call"] == ""
    assert dumped["caller_cmdb"] == ""
    assert dumped["callee_cmdb"] == ""


def test_sq02_reports_unmatched_view_as_success():
    """dynamicView без TC в каталоге даёт успешную строку с пустым code."""
    data = _workspace(
        [{"id": "100", "order": 1, "description": "GET /api/v1/orders"}]
    )
    data["views"]["dynamicViews"][0]["key"] = "1001"

    is_check, rows = analyze_sq02_workspace(
        data, "MPBX", tc_catalog=["MPBX.001"]
    )

    assert is_check is True
    assert len(rows) == 1
    row = rows[0]
    assert row["code"] == ""
    assert row["step"] == 0
    assert row["call"] == ""
    assert row["caller_cmdb"] == ""
    assert row["callee_cmdb"] == ""
    assert row["status"] == "OK"
    assert row["check"] is True
    assert row["name"] == (
        'Отсутствует TC для dynamicView с кодом "1001" и именем "TC 1"'
    )


def test_sq02_matches_catalog_tc_without_cmdb_prefix():
    data = _workspace(
        [{"id": "100", "order": 1, "description": "GET /api/v1/orders"}]
    )
    data["views"]["dynamicViews"][0]["key"] = "CJ-00-00-16-45_TC_01_getServicesInfo"

    is_check, rows = analyze_sq02_workspace(
        data,
        "MPBX",
        tc_catalog=["MPBX.CJ-00-00-16-45_TC_01_getServicesInfo"],
    )

    assert is_check is True
    assert rows[0]["code"] == "MPBX.CJ-00-00-16-45_TC_01_getServicesInfo"
    assert rows[0]["status"] == "OK"


def test_sq02_does_not_add_missing_product_prefix():
    """Если в коде API нет префикса, key с префиксом не сопоставляется."""
    data = _workspace(
        [{"id": "100", "order": 1, "description": "GET /api/v1/orders"}]
    )
    data["views"]["dynamicViews"][0]["key"] = "CALLER.TC1"

    is_check, rows = analyze_sq02_workspace(
        data, "CALLER", tc_catalog=["TC1"]
    )

    assert is_check is True
    assert rows[0]["code"] == ""
    assert "Отсутствует TC" in rows[0]["name"]


def test_sq02_matches_exact_view_key_to_api_code():
    """key ``MOBILEAPP.0013`` совпадает с кодом API без преобразований."""
    data = _workspace(
        [{"id": "100", "order": 1, "description": "GET /api/v1/orders"}]
    )
    data["views"]["dynamicViews"][0]["key"] = "MOBILEAPP.0013"

    is_check, rows = analyze_sq02_workspace(
        data, "MOBILEAPP", tc_catalog=["MOBILEAPP.0013"]
    )

    assert is_check is True
    assert len(rows) == 1
    assert rows[0]["code"] == "MOBILEAPP.0013"
    assert rows[0]["check"] is True


def test_sq02_matches_short_view_key_to_long_catalog_code():
    """key ``0013`` сопоставляется с полным кодом каталога ``MOBILEAPP.0013``."""
    data = _workspace(
        [{"id": "100", "order": 1, "description": "GET /api/v1/orders"}]
    )
    data["views"]["dynamicViews"][0]["key"] = "0013"

    is_check, rows = analyze_sq02_workspace(
        data, "MOBILEAPP", tc_catalog=["MOBILEAPP.0013"]
    )

    assert is_check is True
    assert len(rows) == 1
    assert rows[0]["code"] == "MOBILEAPP.0013"
    assert rows[0]["check"] is True


def test_sq02_mixed_matched_and_unmatched_views():
    """Несопоставленная view не мешает результатам по TC и не валит проверку."""
    data = _workspace(
        [{"id": "100", "order": 1, "description": "GET /api/v1/orders"}]
    )
    data["views"]["dynamicViews"][0]["key"] = "001"
    data["views"]["dynamicViews"].append(
        {
            "key": "UNKNOWN",
            "title": "Неизвестная возможность",
            "relationships": [],
        }
    )

    is_check, rows = analyze_sq02_workspace(
        data, "MPBX", tc_catalog=["MPBX.001"]
    )

    assert is_check is True
    assert len(rows) == 2
    assert [row["code"] for row in rows] == ["MPBX.001", ""]
    assert rows[0]["status"] == "OK"
    assert rows[1]["name"] == (
        'Отсутствует TC для dynamicView с кодом "UNKNOWN" '
        'и именем "Неизвестная возможность"'
    )


def test_load_tc_catalog_uses_product_card_and_responsibility(monkeypatch):
    from types import SimpleNamespace

    from src_fitness_functions.sdk import sequence_utils

    calls = []

    def _product(code):
        calls.append(("product", code))
        return {"id": 412}

    def _responsibility(product_id):
        calls.append(("responsibility", product_id))
        return [{"code": "MPBX.001"}, {"code": ""}, "bad"]

    monkeypatch.setattr(
        sequence_utils,
        "get_beeatlas_api",
        lambda: SimpleNamespace(
            fetch_product_by_code=_product,
            fetch_capability_responsibility=_responsibility,
        ),
    )

    assert sequence_utils._load_tc_catalog("mpbx") == ["MPBX.001"]
    assert calls == [("product", "mpbx"), ("responsibility", 412)]


def test_capability_catalog_uses_capability_gateway_path(monkeypatch):
    from src_fitness_functions.beeatlas_api import BeeAtlasAPI

    api = BeeAtlasAPI(
        gateway_url="https://gateway.test", api_key="k", api_secret="s"
    )
    calls = []

    def _get(path):
        calls.append(path)
        return {"responsibility": [{"code": "MPBX.001"}], "implemented": []}

    monkeypatch.setattr(api._http, "get", _get)

    assert api.fetch_capability_responsibility(412) == [{"code": "MPBX.001"}]
    assert calls == ["/capability/api/v1/tech-capabilities/product/412"]


def test_sq02_endpoint_returns_structured_details(client, monkeypatch):
    from uuid import uuid4

    from src_fitness_functions.api import ff_sq_02
    from src_fitness_functions.sdk import sequence_utils

    data = _workspace(
        [{"id": "100", "order": 1, "description": "GET /api/v1/orders"}]
    )
    monkeypatch.setattr(ff_sq_02, "get_workspace_json_cached", lambda doc_id: data)
    monkeypatch.setattr(
        sequence_utils, "_load_tc_catalog", lambda cmdb: ["CALLER.TC1"]
    )

    response = client.post(
        "/api/v1/ff/sq02?docId=1",
        json={"callId": str(uuid4()), "productCode": "CALLER"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["isCheck"] is True
    row = body["details"][0]
    assert row["code"] == "CALLER.TC1"
    assert row["step"] == 1
    assert row["call"] == "GET /api/v1/orders"
    assert row["caller_cmdb"] == "CALLER"
    assert row["callee_cmdb"] == "CALLEE"
    assert row["check"] is True
