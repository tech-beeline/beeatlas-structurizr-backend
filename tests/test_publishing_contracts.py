"""Контракты публикации: URL, ключи payload и source для внешних систем."""

from __future__ import annotations

import json
from types import SimpleNamespace

from structurizr_utils.models.model_beeatlas import TechnicalCapability
from structurizr_utils.publishing import assessments, capability, technology, workspace
from structurizr_utils.publishing import api as publishing_api


def _tc() -> TechnicalCapability:
    return TechnicalCapability(
        code="TC1",
        name="Capability",
        description="Description",
        author="architect",
        status="Approved",
        parents=[{"code": "BC1"}],
        system={"code": "CMDB"},
        owner="architect",
        version="1.0",
        goal_from="",
        goal_to="",
    )


class _Response:
    def __init__(self, status_code: int = 200):
        self.status_code = status_code
        self.reason = "OK"
        self.text = ""


def test_publish_capabilities_beeatlas(monkeypatch):
    calls = []

    class FakeClient:
        def put_tech_capability(self, techCapability, source):
            calls.append((techCapability, source))

    monkeypatch.setattr(capability, "CapabilityClient", FakeClient)
    capability.publish_capabilities("CMDB", [_tc()])

    dto, source = calls[0]
    assert source == "structurizr"
    assert dto["code"] == "CMDB.TC1"
    assert dto["targetSystemCode"] == "CMDB"
    assert dto["parents"] == ["BC1"]
    assert dto["owner"] == "architect"


def test_publish_capabilities_sparx(monkeypatch):
    calls = []

    def fake_put(url, data=None, headers=None, verify=None, timeout=None):
        calls.append((url, json.loads(data.decode("utf-8")), headers, verify))
        return _Response()

    monkeypatch.setattr(capability.requests, "put", fake_put)
    capability.publish_capabilities_sparx("CMDB", [_tc()], "https://sparx")

    url, payload, headers, verify = calls[0]
    assert url == "https://sparx/api/v4/tc/CMDB.TC1"
    assert payload["code"] == "CMDB.TC1"
    assert payload["author"] == "architect"
    assert headers["content-type"] == "application/json"
    assert verify is False


def test_publish_product_tech_relations(monkeypatch):
    calls = []

    monkeypatch.setattr(
        technology,
        "build_tech_workspace_context",
        lambda data, cmdb: SimpleNamespace(tech_container_map={"java": "c1, "}),
    )
    monkeypatch.setattr(
        technology,
        "get_cached_techradar_catalog",
        lambda: ([{"id": 7, "label": "Java"}, {"id": 8, "label": "Kotlin"}], []),
    )
    monkeypatch.setattr(
        technology,
        "post_product_tech_relation",
        lambda cmdb, techId: calls.append((cmdb, techId)),
    )

    technology.publish_product_tech_relations({}, "CMDB")
    assert calls == [("CMDB", 7)]


def test_publish_system_relations_uses_pipeline_source(monkeypatch):
    calls = []

    monkeypatch.setattr(
        publishing_api,
        "put_product_relations",
        lambda cmdb, relations, from_on_premises: calls.append(
            (cmdb, relations, from_on_premises)
        ),
    )

    system = publishing_api.build_beeatlas_system(
        SimpleNamespace(
            code="CMDB",
            name="System",
            description="",
            version="1",
            status="Actual",
            author="architect",
            containers=[
                SimpleNamespace(
                    code="c1.CMDB",
                    name="c1",
                    description="",
                    version="1",
                    interfaces=[
                        SimpleNamespace(
                            code="api.c1.CMDB",
                            name="api",
                            description="",
                            version="1",
                            status="Actual",
                            protocol="rest",
                            implements="CMDB.TC1",
                            specification="https://spec",
                            methods=[
                                SimpleNamespace(
                                    name="GET /x",
                                    description=None,
                                    implements="CMDB.TC1",
                                    rps=10.0,
                                    latency=None,
                                    error_rate=None,
                                )
                            ],
                        )
                    ],
                )
            ],
        )
    )

    publishing_api.publish_system_relations("CMDB", system, from_on_premises=False)

    cmdb, relations, from_on_premises = calls[0]
    assert cmdb == "CMDB" and from_on_premises is False
    assert relations.relations[0].code == "c1"
    assert relations.relations[0].interfaces[0].code == "api"
    assert relations.relations[0].interfaces[0].capabilityCode == "CMDB.TC1"


def test_finalize_system_fixes_capability_codes(monkeypatch):
    class FakeClient:
        def get_tech_capability_resp(self, product_id):
            return {"responsibility": [{"code": "CMDB.TC1"}]}

    monkeypatch.setattr(publishing_api, "CapabilityClient", FakeClient)

    system = publishing_api.build_beeatlas_system(
        SimpleNamespace(
            code="CMDB",
            name="System",
            description="",
            version="1",
            status="Actual",
            author="architect",
            containers=[
                SimpleNamespace(
                    code="c1.CMDB",
                    name="c1",
                    description="",
                    version="1",
                    interfaces=[
                        SimpleNamespace(
                            code="api.c1.CMDB",
                            name="api",
                            description="",
                            version="1",
                            status="Actual",
                            protocol="rest",
                            implements="TC1",
                            specification="https://spec",
                            methods=[
                                SimpleNamespace(
                                    name="GET /x",
                                    description=None,
                                    implements="UNKNOWN",
                                    rps=None,
                                    latency=None,
                                    error_rate=None,
                                )
                            ],
                        )
                    ],
                )
            ],
        )
    )

    publishing_api.finalize_system(system, "CMDB", 42)

    interface = system.containers[0].interfaces[0]
    assert interface.implements == "CMDB.TC1"
    assert interface.methods[0].implements is None


def test_publish_system_to_sparx(monkeypatch):
    calls = []

    def fake_put(url, data=None, headers=None, verify=None, timeout=None):
        calls.append((url, verify))
        return _Response()

    monkeypatch.setattr(publishing_api.requests, "put", fake_put)
    system = publishing_api.build_beeatlas_system(
        SimpleNamespace(
            code="CMDB",
            name="System",
            description="",
            version="1",
            status="Actual",
            author="architect",
            containers=[],
        )
    )
    publishing_api.publish_system("CMDB", system, "https://sparx")
    assert calls == [("https://sparx/api/v4/systems/CMDB", False)]


def test_post_assessments_to_sparx(monkeypatch):
    calls = []

    def fake_post(url, data=None, headers=None, verify=None):
        calls.append((url, json.loads(data.decode("utf-8")), verify))
        return _Response()

    monkeypatch.setattr(assessments.requests, "post", fake_post)
    result = [
        {
            "code": "CTX.01",
            "isCheck": False,
            "assessmentDescription": "desc",
            "resultDetails": "details",
            "assessmentObjects": [],
        }
    ]

    assessments.post_assessments_to_sparx("CMDB", result, "https://sparx")

    url, payload, verify = calls[0]
    assert url == "https://sparx/api/v4/systems/CMDB/assessments"
    assert set(payload) == {
        "system_code",
        "fitness_function_code",
        "assessment_date",
        "assessment_description",
        "status",
        "result_details",
    }
    assert payload["status"] == 404
    assert verify is False


def test_post_results_to_ff_manager(monkeypatch):
    calls = []

    class FakeClient:
        def post_fitness_functions(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(assessments, "FitnessFunctionClient", FakeClient)
    result = [
        {
            "code": "CTX.01",
            "isCheck": True,
            "assessmentDescription": "desc",
            "resultDetails": "details",
            "assessmentObjects": [{"isCheck": True, "details": [{"A": "B"}]}],
        }
    ]

    assessments.post_results_to_ff_manager("CMDB", result, 123)

    call = calls[0]
    assert call["source_type"] == "pipeline"
    assert call["source_id"] == 123
    assert call["requests"][0]["assessmentObjects"][0]["details"] == [
        {"key": "name", "value": "A"},
        {"key": "value", "value": "B"},
    ]


def test_publish_json_workspace_cli(monkeypatch, tmp_path):
    calls = []

    def fake_run(command, capture_output, text):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(workspace.subprocess, "run", fake_run)
    monkeypatch.setattr(workspace.tempfile, "gettempdir", lambda: str(tmp_path))

    assert workspace.publish_json_workspace("CMDB", 42, "key", "secret", {"model": {}}) is True

    command = calls[0]
    assert command[0].endswith("structurizr.sh")
    assert command[1] == "push"
    assert command[command.index("-id") + 1] == "42"
    assert command[command.index("-merge") + 1] == "false"
    assert not (tmp_path / "workspace_CMDB.json").exists()
