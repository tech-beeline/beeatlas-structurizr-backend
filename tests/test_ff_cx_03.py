"""Тесты эндпоинта CX.03 — CJ, построенные на BPMN и не являющиеся черновиками.

Проверка идёт не по модели workspace, а по внешним API:
Products (``/product/api/v1/product/{code}`` → ``product_id``) и
CX (``/cx/api/cx/v1/product/cj?idProduct=...`` → список CJ).
Оба клиента подменяются заглушками из фикстуры ``fake_gateway``.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

PRODUCT_ID = 4242


def _cj(
    cj_id: int,
    unique_ident: str,
    name: str,
    *,
    last_modified: str = "",
    created: str = "",
    draft: Any = None,
    bpmn: Any = None,
) -> Dict[str, Any]:
    """Один Customer Journey в форме ``CjResponseDto``."""
    row: Dict[str, Any] = {"id": cj_id, "uniqueIdent": unique_ident, "name": name}
    if last_modified:
        row["lastModifiedDate"] = last_modified
    if created:
        row["createdDate"] = created
    if draft is not None:
        row["draft"] = draft
    if bpmn is not None:
        row["bpmn"] = bpmn
    return row


class TestFfCx03:
    URL = "/api/v1/ff/cx03"
    PRODUCT_CODE = "FDMSHOWCASEAPP"
    # Документ проверкой не запрашивается — docId нужен только как гейт контракта.
    DOC_ID = 1

    @pytest.fixture
    def fake_gateway(self, monkeypatch: pytest.MonkeyPatch) -> Dict[str, Any]:
        """
        Заглушки Products API и CX API.

        Возвращает изменяемое состояние: тесты правят ``state["product"]`` /
        ``state["cj"]``, а ``state["cj_product_id"]`` фиксирует, с каким
        ``product_id`` запрашивались CJ.
        """
        state: Dict[str, Any] = {
            "product": {
                "id": PRODUCT_ID,
                "alias": self.PRODUCT_CODE,
                "name": "FDM Showcase",
            },
            "cj": [
                # опубликован, создан из BPMN
                _cj(
                    101,
                    "CJ-101",
                    "Оформление заказа",
                    last_modified="2026-08-01T10:00:00",
                    draft=False,
                    bpmn=True,
                ),
                # черновик, создан в BeeAtlas
                _cj(
                    102,
                    "CJ-102",
                    "Оплата",
                    created="2026-07-01T10:00:00",
                    draft=True,
                    bpmn=False,
                ),
            ],
        }

        def fake_fetch_product(_self: Any, code: str, **_kwargs: Any) -> Any:
            return state["product"]

        def fake_fetch_cj(_self: Any, product_id: Any, **_kwargs: Any) -> List[Dict[str, Any]]:
            # Повторяем защиту реального клиента: без валидного id запроса нет.
            if not isinstance(product_id, int) or isinstance(product_id, bool) or product_id <= 0:
                return []
            state["cj_product_id"] = product_id
            return state["cj"]

        monkeypatch.setattr(
            "src_fitness_functions.beeatlas_api.BeeAtlasAPI.fetch_product_by_code",
            fake_fetch_product,
        )
        monkeypatch.setattr(
            "src_fitness_functions.beeatlas_api.BeeAtlasAPI.fetch_product_cj",
            fake_fetch_cj,
        )
        return state

    def _post(self, client: TestClient, doc_id: int = DOC_ID, product_code: str = PRODUCT_CODE):
        return client.post(
            self.URL,
            params={"docId": doc_id},
            json={"callId": str(uuid.uuid4()), "productCode": product_code},
        )

    def test_works_without_doc_id(self, client: TestClient, fake_gateway) -> None:
        """docId не обязателен: документа нет, проверка всё равно выполняется."""
        body = {"callId": str(uuid.uuid4()), "productCode": self.PRODUCT_CODE}
        response = client.post(self.URL, json=body)
        assert response.status_code == 200, response.text
        assert response.json()["isCheck"] is True

    def test_document_is_not_fetched(self, client: TestClient, fake_gateway) -> None:
        """docId — только гейт контракта: отсутствующий документ проверке не мешает."""
        response = self._post(client, doc_id=999999)
        assert response.status_code == 200, response.text
        assert response.json()["isCheck"] is True

    def test_happy_path(self, client: TestClient, fake_gateway) -> None:
        response = self._post(client)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is True
        # Возвращаются все найденные CJ: подходящий и черновик.
        assert [r["code"] for r in data["details"]] == ["CJ-101", "CJ-102"]

        first = data["details"][0]
        assert first["name"] == "Оформление заказа"
        assert "date" not in first
        assert first["status"] == "OK"
        assert first["check"] is True
        assert first["publicationStatus"] == "Опубликован"
        assert first["journeyType"] == "BPMN"

        # CJ запрашивались по id, полученному из карточки продукта.
        assert fake_gateway["cj_product_id"] == PRODUCT_ID

    def test_draft_cj_is_listed_but_fails_its_row(
        self, client: TestClient, fake_gateway
    ) -> None:
        """Черновик из BeeAtlas попадает в details, но его строка — check: false."""
        second = self._post(client).json()["details"][1]
        assert second["publicationStatus"] == "Черновик"
        assert second["journeyType"] == "BeeAtlas"
        assert second["status"] == "FAIL"
        assert second["check"] is False

    def test_fail_when_all_cj_are_drafts(self, client: TestClient, fake_gateway) -> None:
        """Есть CJ, но все черновики — общей проверке засчитать нечего."""
        fake_gateway["cj"] = [_cj(1, "CJ-D", "Черновик", draft=True, bpmn=True)]
        response = self._post(client)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is False
        row = data["details"][0]
        assert row["check"] is False
        assert row["status"] == "FAIL"
        assert row["journeyType"] == "BPMN"

    def test_fail_when_cj_not_built_on_bpmn(
        self, client: TestClient, fake_gateway
    ) -> None:
        """Опубликован, но создан в BeeAtlas (не из BPMN) — тоже не засчитывается."""
        fake_gateway["cj"] = [_cj(1, "CJ-NB", "Без BPMN", draft=False, bpmn=False)]
        response = self._post(client)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is False
        row = data["details"][0]
        assert row["check"] is False
        assert row["publicationStatus"] == "Опубликован"

    def test_suitable_cj_among_drafts_passes_check(
        self, client: TestClient, fake_gateway
    ) -> None:
        """Достаточно одного подходящего CJ — остальные строки могут быть FAIL."""
        fake_gateway["cj"] = [
            _cj(1, "CJ-DRAFT", "Черновик", draft=True, bpmn=True),
            _cj(2, "CJ-OK", "Годный", draft=False, bpmn=True),
        ]
        response = self._post(client)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is True
        assert [r["check"] for r in data["details"]] == [False, True]

    def test_status_and_type_accept_string_flags(
        self, client: TestClient, fake_gateway
    ) -> None:
        """Значения ``draft``/``bpmn`` могут прийти строками — трактуем их так же."""
        fake_gateway["cj"] = [
            _cj(1, "CJ-STR", "Строковые флаги", draft="false", bpmn="true")
        ]
        response = self._post(client)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is True
        row = data["details"][0]
        assert row["publicationStatus"] == "Опубликован"
        assert row["journeyType"] == "BPMN"
        assert row["check"] is True

    def test_flags_absent_makes_cj_unsuitable(
        self, client: TestClient, fake_gateway
    ) -> None:
        """Без явного ``bpmn = true`` CJ не засчитывается (``draft`` отсутствует — не черновик)."""
        fake_gateway["cj"] = [_cj(1, "CJ-NOFLAGS", "Без флагов")]
        response = self._post(client)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is False
        row = data["details"][0]
        assert row["publicationStatus"] == ""
        assert row["journeyType"] == ""
        assert row["check"] is False

    def test_fail_when_no_cj(self, client: TestClient, fake_gateway) -> None:
        fake_gateway["cj"] = []
        response = self._post(client)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is False
        row = data["details"][0]
        assert row["status"] == "FAIL"
        assert row["check"] is False
        assert "нет описанных Customer Journey" in row["name"]

    def test_fail_when_product_not_found(self, client: TestClient, fake_gateway) -> None:
        fake_gateway["product"] = None
        response = self._post(client, product_code="UNKNOWN")
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is False
        row = data["details"][0]
        assert row["status"] == "FAIL"
        assert "Продукт не найден" in row["name"]

    def test_fail_when_product_has_no_id(self, client: TestClient, fake_gateway) -> None:
        """Карточка без id — CJ запросить нечем, это FAIL, а не падение."""
        fake_gateway["product"] = {"alias": self.PRODUCT_CODE, "name": "Без id"}
        response = self._post(client)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["isCheck"] is False
        assert "нет описанных Customer Journey" in data["details"][0]["name"]


class TestBeeAtlasApiCxMethods:
    """Контракт вызовов gateway (пути и параметры) для Products/CX клиента."""

    @pytest.fixture
    def api(self):
        from src_fitness_functions.beeatlas_api import BeeAtlasAPI

        return BeeAtlasAPI(gateway_url="https://gw.test", api_key="k", api_secret="s")

    def test_fetch_product_by_code_uses_product_gateway_path(self, api) -> None:
        calls: List[Any] = []

        class _HTTP:
            def get(self, path, params=None, **kwargs):
                calls.append((path, params))
                return {"id": 7, "alias": "SHOWCASE"}

        api._http = _HTTP()
        assert api.fetch_product_by_code("SHOWCASE") == {"id": 7, "alias": "SHOWCASE"}
        assert calls == [("/product/api/v1/product/SHOWCASE", None)]

    def test_fetch_product_by_code_returns_none_on_404(self, api) -> None:
        from src_fitness_functions.sdk.exceptions import NotFoundError

        class _HTTP:
            def get(self, path, params=None, **kwargs):
                raise NotFoundError("not found")

        api._http = _HTTP()
        assert api.fetch_product_by_code("UNKNOWN") is None

    def test_fetch_product_by_code_empty_code_makes_no_call(self, api) -> None:
        calls: List[Any] = []

        class _HTTP:
            def get(self, path, params=None, **kwargs):
                calls.append((path, params))
                return {}

        api._http = _HTTP()
        assert api.fetch_product_by_code("   ") is None
        assert calls == []

    def test_fetch_product_cj_passes_id_and_sample(self, api) -> None:
        calls: List[Any] = []

        class _HTTP:
            def get(self, path, params=None, **kwargs):
                calls.append((path, params))
                return [{"id": 1, "uniqueIdent": "CJ-1"}]

        api._http = _HTTP()
        assert api.fetch_product_cj(77) == [{"id": 1, "uniqueIdent": "CJ-1"}]
        assert calls == [
            ("/cx/api/cx/v1/product/cj", {"idProduct": 77, "sample": "ALL"})
        ]

    @pytest.mark.parametrize("bad_id", [None, 0, -1, "abc", ""])
    def test_fetch_product_cj_invalid_id_makes_no_call(self, api, bad_id) -> None:
        calls: List[Any] = []

        class _HTTP:
            def get(self, path, params=None, **kwargs):
                calls.append((path, params))
                return []

        api._http = _HTTP()
        assert api.fetch_product_cj(bad_id) == []
        assert calls == []

    def test_fetch_product_cj_returns_empty_on_error(self, api) -> None:
        class _HTTP:
            def get(self, path, params=None, **kwargs):
                raise RuntimeError("boom")

        api._http = _HTTP()
        assert api.fetch_product_cj(5) == []
