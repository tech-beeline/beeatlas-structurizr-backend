"""SQ.01: вызовы для PlantUML берутся с dynamicView, как в SQ.02."""

from __future__ import annotations

from src_fitness_functions.sdk.sequence_utils import (
    analyze_sq01_workspace,
    analyze_sq02_workspace,
)


def _workspace():
    return {
        "model": {
            "softwareSystems": [
                {
                    "id": "1",
                    "name": "Caller",
                    "properties": {"cmdb": "CALLER"},
                    "containers": [
                        {
                            "id": "11",
                            "name": "caller-service",
                            "relationships": [
                                {
                                    "id": "100",
                                    "sourceId": "11",
                                    "destinationId": "21",
                                    "description": "общее описание модели",
                                    "technology": "REST",
                                },
                                {
                                    "id": "101",
                                    "sourceId": "11",
                                    "destinationId": "21",
                                    "description": "ещё одно общее описание",
                                    "technology": "SOAP",
                                },
                            ],
                        }
                    ],
                },
                {
                    "id": "2",
                    "name": "Callee",
                    "properties": {"cmdb": "CALLEE"},
                    "containers": [{"id": "21", "name": "callee-service"}],
                },
            ]
        },
        "views": {
            "dynamicViews": [
                {
                    "key": "TC1",
                    "title": "TC 1",
                    "elements": [{"id": "11"}, {"id": "21"}],
                    "relationships": [
                        {
                            "id": "100",
                            "order": "1",
                            "description": "GET /specific",
                        },
                        {
                            "id": "101",
                            "order": "2",
                            "description": "SOAP specific",
                        },
                    ],
                }
            ]
        },
    }



def test_sq01_plantuml_uses_view_description_not_model():
    is_check, rows = analyze_sq01_workspace(_workspace(), "CALLER", tc_catalog=["TC1"])

    assert is_check is True
    plantuml = rows[0]["plantUML"]
    assert "GET /specific" in plantuml
    assert "SOAP specific" in plantuml
    assert "общее описание модели" not in plantuml
    assert "ещё одно общее описание" not in plantuml


def test_sq01_and_sq02_see_same_view_calls_without_tech_filter():
    sq01_ok, sq01_rows = analyze_sq01_workspace(_workspace(), "CALLER", tc_catalog=["TC1"])
    sq02_ok, sq02_rows = analyze_sq02_workspace(_workspace(), "CALLER", tc_catalog=["TC1"])

    # Обе проверки видят обе связи (REST и SOAP), фильтра по технологии нет.
    assert sq01_ok is True
    assert sq01_rows[0]["plantUML"].count("->>") == 2
    assert len(sq02_rows) == 2
    assert {row["step"] for row in sq02_rows} == {1, 2}
    assert sq02_ok is False  # у SOAP нет HTTP-метода


def test_sq01_matches_catalog_tc_without_cmdb_prefix():
    """key диаграммы сверяется с каталогом TC с префиксом и без него."""
    is_check, rows = analyze_sq01_workspace(
        _workspace(), "MPBX", tc_catalog=["MPBX.TC1"]
    )

    assert is_check is True
    assert rows[0]["code"] == "MPBX.TC1"
    assert rows[0]["status"] == "OK"


def test_sq01_does_not_add_missing_product_prefix():
    """Если в коде API нет префикса, key с префиксом не считается совпадением."""
    data = _workspace()
    data["views"]["dynamicViews"][0]["key"] = "CALLER.TC1"

    is_check, rows = analyze_sq01_workspace(data, "CALLER", tc_catalog=["TC1"])

    assert is_check is False
    assert rows[0]["code"] == "TC1"
    assert rows[0]["status"] == "FAIL"


def test_sq01_uses_api_code_verbatim_with_short_view_key():
    """Код TC в деталях — из API, даже если key диаграммы без префикса продукта."""
    data = _workspace()
    data["views"]["dynamicViews"][0]["key"] = "BC-019175"

    is_check, rows = analyze_sq01_workspace(
        data, "TP", tc_catalog=["TP.BC-019175"]
    )

    assert is_check is True
    assert rows[0]["code"] == "TP.BC-019175"
    assert rows[0]["status"] == "OK"


def test_sq01_reports_catalog_tc_without_dynamic_view():
    """TC из каталога без dynamicView попадает в детали как FAIL."""
    is_check, rows = analyze_sq01_workspace(
        _workspace(), "CALLER", tc_catalog=["TC1", "TC2"]
    )

    assert is_check is False
    by_code = {row["code"]: row for row in rows}
    assert by_code["TC1"]["check"] is True
    assert by_code["TC2"]["check"] is False
    assert by_code["TC2"]["status"] == "FAIL"


def test_sq01_fails_when_catalog_is_empty():
    is_check, rows = analyze_sq01_workspace(_workspace(), "CALLER", tc_catalog=[])

    assert is_check is False
    assert rows[0]["code"] == "SQ.01"
    assert rows[0]["check"] is False
    assert "capability" in rows[0]["name"].lower()
