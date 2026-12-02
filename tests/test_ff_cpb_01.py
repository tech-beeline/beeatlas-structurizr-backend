"""CPB.01: TC из Capability API и проверка parents workspace."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from src_fitness_functions.sdk import capability_utils


def _workspace_with_capability():
    """Workspace с capability-компонентом, который не должен попасть в CPB.01."""
    return {
        "model": {
            "softwareSystems": [
                {
                    "id": "1",
                    "name": "TrustPayment",
                    "properties": {"cmdb": "TP"},
                    "containers": [
                        {
                            "id": "11",
                            "name": "dp-channel-provider",
                            "components": [
                                {
                                    "id": "111",
                                    "name": "Подключение",
                                    "properties": {
                                        "type": "capability",
                                        "code": "001",
                                        "parents": "BC-019175",
                                    },
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    }


def _fake_api(monkeypatch, *, product_id=44, rows=None, bc_rows=None):
    calls = []

    def _product(code):
        calls.append(("product", code))
        return {"id": product_id}

    def _responsibility(pid, **_kwargs):
        calls.append(("responsibility", pid))
        return rows or []

    def _business_capabilities():
        calls.append(("business_capabilities", None))
        return bc_rows if bc_rows is not None else []

    monkeypatch.setattr(
        capability_utils,
        "get_beeatlas_api",
        lambda: SimpleNamespace(
            fetch_product_by_code=_product,
            fetch_capability_responsibility=_responsibility,
            fetch_business_capabilities=_business_capabilities,
        ),
    )
    return calls


def _workspace_with_parent(parent: str):
    data = _workspace_with_capability()
    data["model"]["softwareSystems"][0]["containers"][0]["components"][0][
        "properties"
    ]["parents"] = parent
    return data


def test_cpb01_returns_api_codes_only(monkeypatch):
    _fake_api(
        monkeypatch,
        rows=[
            {"code": "BC-019175", "name": "Определение возможности"},
            {"code": "BC-019177", "name": "Подключение"},
        ],
        bc_rows=[{"code": "BC-019172", "name": "Родительская BC"}],
    )

    is_check, rows = capability_utils.analyze_cpb01_workspace(
        _workspace_with_parent("BC-019172"), "TP"
    )

    assert is_check is True
    assert [row["code"] for row in rows] == ["BC-019175", "BC-019177"]
    assert {row["source"] for row in rows} == {"Landscape"}


def test_cpb01_fails_when_workspace_parent_is_technical(monkeypatch):
    _fake_api(
        monkeypatch,
        rows=[{"code": "BC-019175", "name": "Определение возможности"}],
        bc_rows=[{"code": "BC-019172", "name": "Родительская BC"}],
    )

    is_check, rows = capability_utils.analyze_cpb01_workspace(
        _workspace_with_parent("BC-019175"), "TP"
    )

    assert is_check is False
    by_code = {row["code"]: row for row in rows}
    assert by_code["TP.001"]["check"] is False
    assert by_code["TP.001"]["source"] == "Structurizr"
    assert "является technical capability" in by_code["TP.001"]["name"]


def test_cpb01_fails_when_workspace_parent_is_absent(monkeypatch):
    _fake_api(
        monkeypatch,
        rows=[{"code": "BC-019175", "name": "TC"}],
        bc_rows=[{"code": "BC-019172", "name": "Родительская BC"}],
    )

    is_check, rows = capability_utils.analyze_cpb01_workspace(
        _workspace_with_parent("BC-999999"), "TP"
    )

    assert is_check is False
    assert "отсутствует в BeeAtlas" in rows[-1]["name"]


def test_cpb01_does_not_add_workspace_only_capability(monkeypatch):
    _fake_api(monkeypatch, rows=[])

    is_check, rows = capability_utils.analyze_cpb01_workspace(
        _workspace_with_capability(), "TP"
    )

    assert is_check is False
    assert len(rows) == 1
    assert rows[0]["code"] == "CPB.01"
    assert "001" not in {row["code"] for row in rows}
    assert "TP.001" not in {row["code"] for row in rows}


def test_cpb01_ignores_legacy_env_product_id(monkeypatch):
    """Старая переменная окружения больше не влияет на выбор продукта."""
    calls = _fake_api(monkeypatch, rows=[{"code": "BC-019175", "name": "TC"}])
    monkeypatch.setenv("CAPABILITY_PRODUCT_ID", "999")

    is_check, rows = capability_utils.analyze_cpb01_workspace({}, "TP")

    assert is_check is True
    assert rows[0]["code"] == "BC-019175"
    assert calls == [("product", "TP"), ("responsibility", 44)]


def test_cpb01_resolves_product_id_by_alias(monkeypatch):
    calls = _fake_api(monkeypatch, rows=[{"code": "BC-019175", "name": "TC"}])

    is_check, rows = capability_utils.analyze_cpb01_workspace({}, "TP")

    assert is_check is True
    assert rows[0]["code"] == "BC-019175"
    assert calls == [("product", "TP"), ("responsibility", 44)]


def test_cpb01_respects_explicit_landscape_without_api(monkeypatch):
    def _fail():
        raise AssertionError("API не должен вызываться при явном landscape")

    monkeypatch.setattr(capability_utils, "get_beeatlas_api", _fail)

    is_check, rows = capability_utils.analyze_cpb01_workspace(
        {}, "TP", landscape=[{"code": "BC-019175", "name": "TC"}]
    )

    assert is_check is True
    assert [row["code"] for row in rows] == ["BC-019175"]


def test_cpb01_endpoint_resolves_alias_and_returns_raw_codes(client, monkeypatch):
    from src_fitness_functions.api import ff_cpb_01

    monkeypatch.setattr(ff_cpb_01, "get_workspace_json_cached", lambda doc_id: {})
    _fake_api(monkeypatch, rows=[{"code": "BC-019175", "name": "TC"}])

    response = client.post(
        "/api/v1/ff/cpb01?docId=1",
        json={"callId": str(uuid4()), "productCode": "TP"},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["isCheck"] is True
    assert [row["code"] for row in body["details"]] == ["BC-019175"]
    assert body["details"][0]["source"] == "Landscape"
