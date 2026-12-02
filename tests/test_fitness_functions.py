"""
Тесты на роутер `src/routers/fitness_functions.py`.

Каждый тест следует сценарию из ТЗ: тестовый workspace.dsl сначала
заливается через `/api/v1/workspace/conversion2doc`, полученный `doc_id`
передаётся в проверяемый эндпоинт.

Покрывает:
    POST /api/v1/workspace/{docId}            (publish to Structurizr)
    POST /api/v1/workspace/{docId}/fdm        (full FDM cycle)
    POST /api/v1/dsl2fdm                      (DSL → FDM)
    POST /api/v1/fitness-function/local/{docId}
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from routers.errors import INTERNAL_CHECKS_ERROR, INTERNAL_PUBLISH_ERROR


# ---------------------------------------------------------------------------
# POST /api/v1/workspace/{docId}
# ---------------------------------------------------------------------------
class TestUploadWorkspaceStructurizr:
    def test_successful_publish(self, client: TestClient, uploaded_doc_id: int) -> None:
        response = client.post(f"/api/v1/workspace/{uploaded_doc_id}")
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["details"] == "Ok"
        # workspace_id извлекается из последнего сегмента structurizrApiUrl
        # fake_product: https://structurizr.test/workspace/42
        assert body["workspace_id"] == "42"

    def test_unknown_document_returns_404(self, client: TestClient) -> None:
        # 99999 нет в in-memory store → fake_get_document бросает HTTPException(404)
        response = client.post("/api/v1/workspace/99999")
        assert response.status_code == 404, response.text

    def test_unknown_product_returns_404(
        self,
        client: TestClient,
        uploaded_doc_id: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr("routers.workspace.get_product", lambda code: None)
        response = client.post(f"/api/v1/workspace/{uploaded_doc_id}")
        assert response.status_code == 404, response.text
        assert "не найден" in response.json()["details"].lower()

    def test_publish_failure_returns_409(
        self,
        client: TestClient,
        uploaded_doc_id: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # publish_json_workspace возвращает False → ответ 409
        monkeypatch.setattr("routers.workspace.publish_json_workspace", lambda *a, **kw: False)
        response = client.post(f"/api/v1/workspace/{uploaded_doc_id}")
        assert response.status_code == 409, response.text


# ---------------------------------------------------------------------------
# POST /api/v1/workspace/{docId}/fdm
# ---------------------------------------------------------------------------
class TestUploadWorkspaceFdm:
    def test_successful_run(self, client: TestClient, uploaded_doc_id: int) -> None:
        response = client.post(f"/api/v1/workspace/{uploaded_doc_id}/fdm")
        assert response.status_code == 201, response.text
        assert response.json() == {"details": "Ok"}

    def test_unknown_document_returns_404(self, client: TestClient) -> None:
        response = client.post("/api/v1/workspace/99999/fdm")
        assert response.status_code == 404, response.text

    def test_unknown_product_returns_404(
        self,
        client: TestClient,
        uploaded_doc_id: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr("routers.fitness_functions.get_product", lambda code: None)
        response = client.post(f"/api/v1/workspace/{uploaded_doc_id}/fdm")
        assert response.status_code == 404, response.text

    def test_calls_publish_architecture_data(
        self,
        client: TestClient,
        uploaded_doc_id: int,
        workspace_cmdb: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        calls = []
        monkeypatch.setattr(
            "routers.fitness_functions.publish_architecture_data",
            lambda **kwargs: calls.append(kwargs),
        )
        response = client.post(f"/api/v1/workspace/{uploaded_doc_id}/fdm")
        assert response.status_code == 201, response.text
        assert calls and calls[0]["cmdb"] == workspace_cmdb
        assert "data" in calls[0] and "product_id" in calls[0]


# ---------------------------------------------------------------------------
# POST /api/v1/dsl2fdm
# ---------------------------------------------------------------------------
class TestDsl2Fdm:
    URL = "/api/v1/dsl2fdm"

    def test_successful_run(self, client: TestClient, workspace_dsl_b64: str) -> None:
        response = client.post(self.URL, json={"workspace": workspace_dsl_b64})
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["details"] == "Ok"
        # Эндпоинт возвращает также workspace_id, извлечённый из structurizrApiUrl.
        assert body.get("workspace_id") == "42"

    def test_invalid_base64_returns_400(self, client: TestClient) -> None:
        response = client.post(self.URL, json={"workspace": "XXXXX"})
        assert response.status_code == 400, response.text

    def test_unknown_product_returns_404(
        self,
        client: TestClient,
        workspace_dsl_b64: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr("routers.fitness_functions.get_product", lambda code: None)
        response = client.post(self.URL, json={"workspace": workspace_dsl_b64})
        assert response.status_code == 404, response.text

    def test_publishes_architecture_and_workspace(
        self,
        client: TestClient,
        workspace_dsl_b64: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        publish_calls = []
        workspace_calls = []
        monkeypatch.setattr(
            "routers.fitness_functions.publish_architecture_data",
            lambda **kwargs: publish_calls.append(kwargs),
        )
        monkeypatch.setattr(
            "routers.fitness_functions.publish_json_workspace",
            lambda **kwargs: workspace_calls.append(kwargs) or True,
        )
        response = client.post(self.URL, json={"workspace": workspace_dsl_b64})
        assert response.status_code == 201, response.text
        assert publish_calls and workspace_calls


# ---------------------------------------------------------------------------
# POST /api/v1/fitness-function/local/{docId}
# ---------------------------------------------------------------------------
class TestFitnessFunctionLocal:
    def test_successful_run(self, client: TestClient, uploaded_doc_id: int) -> None:
        response = client.post(f"/api/v1/fitness-function/local/{uploaded_doc_id}")
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["details"] == "Ok"

    def test_with_pipeline_id_query(self, client: TestClient, uploaded_doc_id: int) -> None:
        response = client.post(
            f"/api/v1/fitness-function/local/{uploaded_doc_id}",
            params={"pipelineId": 12345},
        )
        assert response.status_code == 201, response.text

    def test_unknown_document_returns_404(self, client: TestClient) -> None:
        response = client.post("/api/v1/fitness-function/local/99999")
        assert response.status_code == 404, response.text

    def test_unknown_product_returns_404(
        self,
        client: TestClient,
        uploaded_doc_id: int,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr("routers.fitness_functions.get_product", lambda code: None)
        response = client.post(f"/api/v1/fitness-function/local/{uploaded_doc_id}")
        assert response.status_code == 404, response.text

    def test_posts_to_sparx_and_ff_manager(
        self,
        client: TestClient,
        uploaded_doc_id: int,
        workspace_cmdb: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from structurizr_utils.publishing import assessments

        result = [
            {
                "code": "CTX.01",
                "isCheck": False,
                "resultDetails": "details",
                "assessmentDescription": "desc",
                "assessmentObjects": [{"isCheck": False, "details": [{"K": "V"}]}],
            }
        ]
        monkeypatch.setattr(
            "routers.fitness_functions.collect_fitness_statuses",
            lambda **kwargs: result,
        )
        monkeypatch.setenv("URL_SPARX", "https://sparx.test/")

        sparx_calls = []
        ff_calls = []

        class _Response:
            status_code = 200
            reason = "OK"
            text = ""

        def fake_post(url, data=None, headers=None, verify=None):
            sparx_calls.append((url, data))
            return _Response()

        class FakeClient:
            def post_fitness_functions(self, **kwargs):
                ff_calls.append(kwargs)

        monkeypatch.setattr(assessments.requests, "post", fake_post)
        monkeypatch.setattr(assessments, "FitnessFunctionClient", FakeClient)

        response = client.post(
            f"/api/v1/fitness-function/local/{uploaded_doc_id}",
            params={"pipelineId": 321},
        )
        assert response.status_code == 201, response.text
        assert response.json()["dashboard"] == f"https://dashboard/systems/{workspace_cmdb}"
        assert sparx_calls[0][0] == (
            f"https://sparx.test/api/v4/systems/{workspace_cmdb}/assessments"
        )
        assert ff_calls[0]["source_type"] == "pipeline"
        assert ff_calls[0]["source_id"] == 321


# ---------------------------------------------------------------------------
# Контракт ошибок публикации: поле details, русский текст, без внутренних деталей
# ---------------------------------------------------------------------------
class TestErrorContract:
    def test_document_not_found_has_russian_details(
        self, client: TestClient
    ) -> None:
        response = client.post("/api/v1/workspace/99999")
        assert response.status_code == 404, response.text
        body = response.json()
        assert "detail" not in body
        assert "Документ workspace с id 99999 не найден" in body["details"]

    def test_missing_cmdb_has_actionable_details(
        self, client: TestClient, document_store
    ) -> None:
        doc_id = document_store.upload(
            {"model": {"properties": {}, "softwareSystems": []}}
        )
        response = client.post(f"/api/v1/workspace/{doc_id}")
        assert response.status_code == 400, response.text
        body = response.json()
        assert "detail" not in body
        assert "workspace_cmdb" in body["details"]

    def test_unknown_product_has_actionable_details(
        self, client: TestClient, uploaded_doc_id: int, monkeypatch
    ) -> None:
        monkeypatch.setattr("routers.workspace.get_product", lambda code: None)
        body = client.post(f"/api/v1/workspace/{uploaded_doc_id}").json()
        assert "detail" not in body
        assert "не найден в BeeAtlas" in body["details"]

    def test_cli_failure_returns_generic_text(
        self, client: TestClient, uploaded_doc_id: int, monkeypatch
    ) -> None:
        monkeypatch.setattr(
            "routers.workspace.publish_json_workspace", lambda *a, **kw: False
        )
        response = client.post(f"/api/v1/workspace/{uploaded_doc_id}")
        assert response.status_code == 409, response.text
        body = response.json()
        assert "detail" not in body
        assert body["details"] == INTERNAL_PUBLISH_ERROR

    def test_dsl_invalid_base64_returns_actionable_text(
        self, client: TestClient
    ) -> None:
        response = client.post("/api/v1/dsl2fdm", json={"workspace": "XXXXX"})
        assert response.status_code == 400, response.text
        body = response.json()
        assert "detail" not in body
        assert "base64" in body["details"]

    def test_fdm_internal_failure_hides_stacktrace(
        self, client: TestClient, uploaded_doc_id: int, monkeypatch
    ) -> None:
        def boom(**kwargs):
            raise RuntimeError("stderr: NullPointerException in Structurizr CLI")

        monkeypatch.setattr("routers.fitness_functions.publish_architecture_data", boom)
        response = client.post(f"/api/v1/workspace/{uploaded_doc_id}/fdm")
        assert response.status_code == 503, response.text
        body = response.json()
        assert body["details"] == INTERNAL_PUBLISH_ERROR
        assert "NullPointerException" not in response.text
        assert "stderr" not in response.text

    def test_local_internal_failure_hides_stacktrace(
        self, client: TestClient, uploaded_doc_id: int, monkeypatch
    ) -> None:
        def boom(**kwargs):
            raise RuntimeError("internal checks trace")

        monkeypatch.setattr("routers.fitness_functions.collect_fitness_statuses", boom)
        response = client.post(f"/api/v1/fitness-function/local/{uploaded_doc_id}")
        assert response.status_code == 503, response.text
        body = response.json()
        assert body["details"] == INTERNAL_CHECKS_ERROR
        assert "internal checks trace" not in response.text

    def test_dsl_empty_body_returns_details(self, client: TestClient) -> None:
        response = client.post("/api/v1/dsl2fdm", json={})
        assert response.status_code == 400, response.text
        body = response.json()
        assert "detail" not in body
        assert "workspace" in body["details"]

    def test_dsl_missing_body_returns_details(self, client: TestClient) -> None:
        response = client.post("/api/v1/dsl2fdm")
        assert response.status_code == 400, response.text
        body = response.json()
        assert "detail" not in body
        assert body["details"]

    def test_dsl_conversion_internal_error_is_generic(
        self, client: TestClient, workspace_dsl_b64: str, monkeypatch
    ) -> None:
        def boom(*args, **kwargs):
            raise RuntimeError("Structurizr CLI crashed: stderr text")

        monkeypatch.setattr("routers.fitness_functions.convert_dsl2json", boom)
        response = client.post(
            "/api/v1/dsl2fdm", json={"workspace": workspace_dsl_b64}
        )
        assert response.status_code == 503, response.text
        body = response.json()
        assert body["details"] == INTERNAL_PUBLISH_ERROR
        assert "stderr" not in response.text
