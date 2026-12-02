"""Тесты Products API: назначенные продукту НФТ."""

from __future__ import annotations

from src_fitness_functions.beeatlas_api import BeeAtlasAPI
from src_fitness_functions.sdk.exceptions import NotFoundError


class FakeHTTP:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def get(self, path, params=None, **kwargs):
        self.calls.append((path, params))
        if self.error is not None:
            raise self.error
        return self.response


def _api(fake: FakeHTTP) -> BeeAtlasAPI:
    api = BeeAtlasAPI(
        gateway_url="https://gateway.test", api_key="k", api_secret="s"
    )
    api._http = fake
    return api


def test_fetch_product_nfrs_path_and_params():
    fake = FakeHTTP(response=[{"code": "NFR-1"}, "skip", {"code": "NFR-2"}])
    result = _api(fake).fetch_product_nfrs("CMDB")
    assert fake.calls == [
        ("/product/api/v2/nfr/product", {"alias": "CMDB", "branch": "main"})
    ]
    assert result == [{"code": "NFR-1"}, {"code": "NFR-2"}]


def test_fetch_product_nfrs_not_found():
    assert _api(FakeHTTP(error=NotFoundError("404"))).fetch_product_nfrs("CMDB") == []


def test_fetch_product_nfrs_generic_error():
    assert _api(FakeHTTP(error=RuntimeError("boom"))).fetch_product_nfrs("CMDB") == []


def test_fetch_product_nfrs_non_list_response():
    assert _api(FakeHTTP(response={"unexpected": True})).fetch_product_nfrs("CMDB") == []


def test_fetch_product_nfrs_blank_code_makes_no_call():
    fake = FakeHTTP(response=[{"code": "NFR-1"}])
    assert _api(fake).fetch_product_nfrs("  ") == []
    assert fake.calls == []
