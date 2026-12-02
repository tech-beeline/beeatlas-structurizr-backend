"""Совместимость агрегатора ``collect_fitness_statuses`` со старым набором кодов."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from structurizr_utils.publishing import legacy


EXPECTED_CODES = [
    "EA.0001",
    "CTX.01", "CTX.02", "CTX.03",
    "CPB.01", "CPB.02", "CPB.03", "CPB.04", "CPB.05",
    "TECH.01", "TECH.02", "TECH.03", "TECH.04", "TECH.05", "TECH.06",
    "SQ.01", "SQ.02",
    "DEP.01", "DEP.02", "DEP.03",
    "CNT.01", "CNT.02", "CNT.03",
    "GIT.01",
    "ADR.01",
    "API.01", "API.02", "API.03",
]


def _rows(code: str, status: str = "OK", check: bool = True):
    return [
        {
            "code": code,
            "name": f"{code} detail",
            "status": status,
            "check": check,
        }
    ]


def _single(code: str):
    def _fn(data, cmdb=None, **kwargs):
        return True, _rows(code)

    return _fn


def _ctx(data, cmdb):
    return True, True, True, _rows("CTX.01"), _rows("CTX.02"), _rows("CTX.03")


def _dep(data, cmdb):
    return True, True, True, _rows("DEP.01"), _rows("DEP.02"), _rows("DEP.03")


def _cnt(data, cmdb):
    return True, True, True, _rows("CNT.01"), _rows("CNT.02"), _rows("CNT.03")


def _api(data, cmdb):
    return True, True, True, _rows("API.01"), _rows("API.02"), _rows("API.03")


@pytest.fixture
def patched_analyzers(monkeypatch):
    """Подменяет все анализаторы в namespace агрегатора детерминированными."""
    monkeypatch.setattr(legacy, "analyze_ea_workspace", _single("EA.0001"))
    monkeypatch.setattr(legacy, "analyze_ctx_workspace", _ctx)
    monkeypatch.setattr(
        legacy, "parse_capability_workspace", lambda data, cmdb: SimpleNamespace()
    )
    for name in ("01", "02", "03", "04"):
        monkeypatch.setattr(
            legacy, f"analyze_cpb{name}_workspace", _single(f"CPB.{name}")
        )
    monkeypatch.setattr(
        legacy,
        "cpb05_quality_from_db",
        lambda cmdb: (
            True,
            [
                {
                    "code": "CPB.05",
                    "name": "Описание в целом соответствует методике",
                    "status": "OK",
                    "check": True,
                }
            ],
        ),
    )
    for name in ("01", "02", "03", "04", "05", "06"):
        monkeypatch.setattr(
            legacy, f"analyze_tech{name}_workspace", _single(f"TECH.{name}")
        )
    monkeypatch.setattr(
        legacy, "get_cached_techradar_catalog", lambda: ([{"id": 1, "label": "java"}], [])
    )
    monkeypatch.setattr(legacy, "analyze_sq01_workspace", _single("SQ.01"))
    monkeypatch.setattr(legacy, "analyze_sq02_workspace", _single("SQ.02"))
    monkeypatch.setattr(legacy, "analyze_dep_workspace", _dep)
    monkeypatch.setattr(legacy, "analyze_cnt_workspace", _cnt)
    monkeypatch.setattr(legacy, "analyze_git_workspace", _single("GIT.01"))
    monkeypatch.setattr(legacy, "analyze_adr_workspace", lambda data: (True, _rows("ADR.01")))
    monkeypatch.setattr(legacy, "analyze_api_workspace", _api)


def test_codes_and_order(patched_analyzers):
    result = legacy.collect_fitness_statuses({}, "cmdb", 1, include_ea=True)
    assert [item["code"] for item in result] == EXPECTED_CODES


def test_without_ea_excludes_first_code(patched_analyzers):
    result = legacy.collect_fitness_statuses({}, "cmdb", 1, include_ea=False)
    assert [item["code"] for item in result] == EXPECTED_CODES[1:]


def test_forbidden_codes_absent(patched_analyzers):
    codes = {
        item["code"]
        for item in legacy.collect_fitness_statuses({}, "cmdb", 1, include_ea=True)
    }
    assert not {"SEC.01", "PAT.01", "CX.01", "CX.02", "CX.03", "DEP.04"} & codes


def test_exception_in_one_analyzer_does_not_break_others(patched_analyzers, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(legacy, "analyze_ctx_workspace", boom)
    result = legacy.collect_fitness_statuses({}, "cmdb", 1, include_ea=True)
    codes = [item["code"] for item in result]
    assert not any(code.startswith("CTX.") for code in codes)
    assert "CPB.01" in codes and "API.03" in codes


def test_skip_only_group_is_dropped(patched_analyzers, monkeypatch):
    monkeypatch.setattr(
        legacy,
        "analyze_tech01_workspace",
        lambda data, cmdb: (True, _rows("TECH.01", status="SKIP")),
    )
    codes = {
        item["code"]
        for item in legacy.collect_fitness_statuses({}, "cmdb", 1, include_ea=True)
    }
    assert "TECH.01" not in codes
    assert "TECH.02" in codes


def test_sq_group_runs_without_products_api(patched_analyzers):
    """SQ.01/SQ.02 анализируют dynamicViews без каталога TC из Products API."""
    codes = {
        item["code"]
        for item in legacy.collect_fitness_statuses({}, "cmdb", 1, include_ea=True)
    }
    assert "SQ.01" in codes and "SQ.02" in codes
    assert "DEP.01" in codes


def test_cpb05_suppressed_without_evaluated_tc(patched_analyzers, monkeypatch):
    monkeypatch.setattr(
        legacy,
        "cpb05_quality_from_db",
        lambda cmdb: (
            True,
            [
                {
                    "code": "CPB.05",
                    "name": "Нет оценённых TC по критерию 101 для продукта",
                    "status": "OK",
                    "check": True,
                }
            ],
        ),
    )
    codes = {
        item["code"]
        for item in legacy.collect_fitness_statuses({}, "cmdb", 1, include_ea=True)
    }
    assert "CPB.05" not in codes


def test_assessment_objects_shape(patched_analyzers):
    result = legacy.collect_fitness_statuses({}, "cmdb", 1, include_ea=False)
    adr = next(item for item in result if item["code"] == "ADR.01")
    assert adr["assessmentDescription"] == "Наличие хотя бы одного ADR"
    assert adr["assessmentObjects"] == [
        {"isCheck": True, "details": [{"ADR.01": "ADR.01 detail"}]}
    ]
