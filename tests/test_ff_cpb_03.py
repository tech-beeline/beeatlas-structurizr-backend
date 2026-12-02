"""CPB.03: parents описанных TC должны быть business capability BeeAtlas."""

from types import SimpleNamespace

from src_fitness_functions.beeatlas_api import BeeAtlasAPI
from src_fitness_functions.sdk import capability_utils


def _workspace(*, code: str = "001", parents: str = "BC-019175"):
    return {
        "model": {
            "softwareSystems": [
                {
                    "id": "10",
                    "name": "TP",
                    "properties": {"cmdb": "TP"},
                    "containers": [
                        {
                            "id": "20",
                            "name": "API",
                            "components": [
                                {
                                    "id": "30",
                                    "name": "Тестовая TC",
                                    "properties": {
                                        "type": "capability",
                                        "code": code,
                                        "parents": parents,
                                    },
                                }
                            ],
                        }
                    ],
                }
            ]
        }
    }


def _api(*, bc_rows=None, tech_rows=None):
    return SimpleNamespace(
        fetch_business_capabilities=lambda: bc_rows,
        fetch_product_by_code=lambda code: {"id": 44},
        fetch_capability_responsibility=lambda product_id, **kwargs: tech_rows or [],
    )


def test_cpb03_accepts_parent_from_business_capabilities(monkeypatch):
    monkeypatch.setattr(
        capability_utils,
        "get_beeatlas_api",
        lambda: _api(bc_rows=[{"code": "BC-019175", "name": "BC"}]),
    )

    is_check, rows = capability_utils.analyze_cpb03_workspace(_workspace(), "TP")

    assert is_check is True
    assert rows[0]["code"] == "TP.001"
    assert rows[0]["check"] is True
    assert rows[0]["parents"] == "['BC-019175']"


def test_cpb03_fails_when_parent_is_technical_capability(monkeypatch):
    monkeypatch.setattr(
        capability_utils,
        "get_beeatlas_api",
        lambda: _api(
            bc_rows=[{"code": "BC-OTHER", "name": "Другая BC"}],
            tech_rows=[{"code": "BC-019175", "name": "TC продукта"}],
        ),
    )

    is_check, rows = capability_utils.analyze_cpb03_workspace(_workspace(), "TP")

    assert is_check is False
    assert rows[0]["code"] == "TP.001"
    assert rows[0]["check"] is False
    assert "является technical capability" in rows[0]["name"]


def test_cpb03_fails_when_parent_is_workspace_capability(monkeypatch):
    data = _workspace(parents="TP.002")
    data["model"]["softwareSystems"][0]["containers"][0]["components"].append(
        {
            "id": "31",
            "name": "Вторая TC",
            "properties": {
                "type": "capability",
                "code": "002",
                "parents": "BC-OTHER",
            },
        }
    )
    monkeypatch.setattr(
        capability_utils,
        "get_beeatlas_api",
        lambda: _api(bc_rows=[{"code": "BC-OTHER", "name": "BC"}]),
    )

    is_check, rows = capability_utils.analyze_cpb03_workspace(data, "TP")

    assert is_check is False
    assert rows[0]["code"] == "TP.001"
    assert "является technical capability" in rows[0]["name"]


def test_cpb03_fails_when_parent_is_absent(monkeypatch):
    monkeypatch.setattr(
        capability_utils,
        "get_beeatlas_api",
        lambda: _api(
            bc_rows=[
                {"code": "BC-019175", "name": "Удалённая BC", "deletedDate": "2024-01-01"}
            ]
        ),
    )

    is_check, rows = capability_utils.analyze_cpb03_workspace(_workspace(), "TP")

    assert is_check is False
    assert rows[0]["check"] is False
    assert "отсутствует в BeeAtlas" in rows[0]["name"]


def test_cpb03_fails_when_business_catalog_unavailable(monkeypatch):
    monkeypatch.setattr(
        capability_utils,
        "get_beeatlas_api",
        lambda: _api(bc_rows=None),
    )

    is_check, rows = capability_utils.analyze_cpb03_workspace(_workspace(), "TP")

    assert is_check is False
    assert rows[0]["check"] is False
    assert "каталог business capability BeeAtlas недоступен" in rows[0]["name"]


def test_cpb03_fails_when_no_capabilities(monkeypatch):
    monkeypatch.setattr(
        capability_utils,
        "get_beeatlas_api",
        lambda: _api(bc_rows=[]),
    )

    is_check, rows = capability_utils.analyze_cpb03_workspace(
        {"model": {"softwareSystems": []}}, "TP"
    )

    assert is_check is False
    assert rows[0]["code"] == "CPB.03"
    assert rows[0]["check"] is False


def test_fetch_business_capabilities_uses_gateway_catalog(monkeypatch):
    api = BeeAtlasAPI(
        gateway_url="https://gateway.test",
        api_key="key",
        api_secret="secret",
    )
    calls = []

    def fake_get(path, **kwargs):
        calls.append((path, kwargs))
        return [
            {"code": "BC-1", "name": "BC"},
            {"name": "без кода"},
        ]

    monkeypatch.setattr(api._http, "get", fake_get)

    rows = api.fetch_business_capabilities()

    assert calls == [
        (
            "/capability/api/v1/business-capability",
            {"params": {"findBy": "ALL"}},
        )
    ]
    assert rows == [{"code": "BC-1", "name": "BC"}]
