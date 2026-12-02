"""Тесты эндпоинта ADR.02 (асинхронная внешняя проверка FF Manager)."""

from __future__ import annotations

import inspect
from uuid import uuid4

from fastapi.testclient import TestClient


WORKSPACE = {
    "documentation": {
        "decisions": [
            {
                "id": "ADR-1",
                "title": "Кэширование",
                "status": "Accepted",
                "content": "Используем Redis для кэша.",
            }
        ]
    }
}

NFRS = [
    {
        "id": 1,
        "code": "NFR-1",
        "name": "Производительность",
        "description": "Ответ не дольше 200 мс",
        "patterns": [
            {
                "code": "PAT-1",
                "name": "Кэширование",
                "description": "Кэш на чтение",
                "rule": "cache",
                "isAntiPattern": False,
            }
        ],
    }
]

ANSWER = (
    '{"implemented":[{"nfr_code":"NFR-1",'
    '"implementation":"ADR вводит Redis-кэш для горячих запросов."}]}'
)


class FakeLLM:
    def __init__(self, configured=True, answers=None, error=None):
        self.configured = configured
        self.answers = list(answers or [ANSWER])
        self.error = error
        self.calls = 0

    def is_configured(self):
        return self.configured

    async def acomplete(self, **kwargs):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.answers.pop(0) if self.answers else '{"implemented":[]}'


class FakeAPI:
    def __init__(self, nfrs=None, error=None):
        self.nfrs = NFRS if nfrs is None else nfrs
        self.error = error
        self.calls = []

    def fetch_product_nfrs(self, code):
        self.calls.append(code)
        if self.error is not None:
            raise self.error
        return self.nfrs


class FakeFFManager:
    def __init__(self, configured=True):
        self.configured = configured
        self.calls = []

    def is_configured(self):
        return self.configured

    async def post_webhook(self, **kwargs):
        self.calls.append(kwargs)


def _post(client: TestClient, doc_id: int = 1, call_id: str | None = None):
    return client.post(
        "/api/v1/ff/adr02",
        params={"docId": doc_id},
        json={
            "callId": call_id or str(uuid4()),
            "productCode": "CMDB",
        },
    )


def _patch(monkeypatch, *, llm=None, api=None, ff=None):
    from src_fitness_functions.api import ff_adr_02

    llm = llm or FakeLLM()
    api = api or FakeAPI()
    ff = ff or FakeFFManager()
    monkeypatch.setattr(
        ff_adr_02, "get_workspace_json_cached", lambda doc_id: WORKSPACE
    )
    monkeypatch.setattr(ff_adr_02, "get_llm_client", lambda: llm)
    monkeypatch.setattr(ff_adr_02, "get_beeatlas_api", lambda: api)
    monkeypatch.setattr(ff_adr_02, "get_ff_manager_client", lambda: ff)
    return llm, api, ff


def test_returns_501_without_doc_id(client: TestClient):
    response = client.post(
        "/api/v1/ff/adr02",
        json={"callId": str(uuid4()), "productCode": "CMDB"},
    )
    assert response.status_code == 501, response.text
    body = response.json()
    assert body["isCheck"] is False
    assert body["countDetail"] == 0
    assert "Not implemented" in body["details"]


def test_returns_404_for_unknown_document(client: TestClient):
    response = _post(client, doc_id=999999)
    assert response.status_code == 404, response.text
    assert response.json()["isCheck"] is False


def test_accepts_call_and_sends_webhook(client: TestClient, monkeypatch):
    call_id = str(uuid4())
    llm, api, ff = _patch(monkeypatch)

    response = _post(client, call_id=call_id)

    assert response.status_code == 202, response.text
    assert response.json() == {"callId": call_id, "status": "accepted"}
    assert api.calls == ["CMDB"]
    assert llm.calls == 1
    assert ff.calls == [
        {
            "call_id": call_id,
            "is_check": True,
            "details": [
                {
                    "adr_code": "ADR-1",
                    "adr_name": "Кэширование",
                    "nfr_code": "NFR-1",
                    "nfr_name": "Производительность",
                    "check": "True",
                    "implementation": (
                        "ADR вводит Redis-кэш для горячих запросов."
                    ),
                }
            ],
            "count_detail": 1,
            "success_detail": 1,
        }
    ]


def test_webhook_false_when_no_links(client: TestClient, monkeypatch):
    call_id = str(uuid4())
    _, _, ff = _patch(monkeypatch, llm=FakeLLM(answers=['{"implemented":[]}']))

    response = _post(client, call_id=call_id)

    assert response.status_code == 202, response.text
    assert ff.calls[0]["is_check"] is False
    assert ff.calls[0]["details"] == []
    assert ff.calls[0]["count_detail"] == 0
    assert ff.calls[0]["success_detail"] == 0


def test_webhook_reports_llm_error(client: TestClient, monkeypatch):
    call_id = str(uuid4())
    _, _, ff = _patch(
        monkeypatch, llm=FakeLLM(error=RuntimeError("llm down"))
    )

    response = _post(client, call_id=call_id)

    assert response.status_code == 202, response.text
    assert ff.calls[0]["is_check"] is False
    details = ff.calls[0]["details"]
    assert details.startswith("Ошибка взаимодействия с LLM")
    assert "llm down" in details
    assert "ADR-1" in details
    assert ff.calls[0]["count_detail"] == 0
    assert ff.calls[0]["success_detail"] == 0


def test_returns_503_when_llm_not_configured(client: TestClient, monkeypatch):
    _, _, ff = _patch(monkeypatch, llm=FakeLLM(configured=False))

    response = _post(client)

    assert response.status_code == 503, response.text
    assert "Ошибка взаимодействия с LLM" in response.json()["details"]
    assert ff.calls == []


def test_returns_503_when_ff_manager_not_configured(client: TestClient, monkeypatch):
    _patch(monkeypatch, ff=FakeFFManager(configured=False))

    response = _post(client)

    assert response.status_code == 503, response.text
    assert "FF Manager" in response.json()["details"]


def test_webhook_empty_details_when_no_nfrs(client: TestClient, monkeypatch):
    _, _, ff = _patch(monkeypatch, api=FakeAPI(nfrs=[]))

    response = _post(client)

    assert response.status_code == 202, response.text
    assert ff.calls[0]["is_check"] is False
    assert ff.calls[0]["details"] == []
    assert ff.calls[0]["count_detail"] == 0


def test_webhook_internal_error_when_nfr_source_fails(
    client: TestClient, monkeypatch
):
    _, _, ff = _patch(
        monkeypatch, api=FakeAPI(error=RuntimeError("nfr down"))
    )

    response = _post(client)

    assert response.status_code == 202, response.text
    assert ff.calls[0]["is_check"] is False
    assert "Внутренняя ошибка" in ff.calls[0]["details"]


def test_llm_error_details_deduplicates_and_limits_codes():
    from src_fitness_functions.api.ff_adr_02 import _llm_error_details

    errors = [
        {
            "adr_code": str(i),
            "adr_name": f"ADR {i}",
            "reason": f"LLM call failed for prompt=adr02:{i}: timeout",
        }
        for i in range(1, 13)
    ]
    text = _llm_error_details(errors)
    assert text.count("timeout") == 1
    assert text.startswith("Ошибка взаимодействия с LLM: timeout")
    assert "ADR: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 и ещё 2" in text


def test_invalid_call_id_returns_validation_error(client: TestClient):
    response = _post(client, call_id="not-a-uuid")
    assert response.status_code in (400, 422), response.text


def test_openapi_contains_adr02(client: TestClient):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/ff/adr02" in paths


def test_adr02_absent_from_legacy_aggregators():
    from structurizr_utils.publishing import legacy

    source = inspect.getsource(legacy)
    assert "ADR.02" not in source
    assert "adr02" not in source.lower()
