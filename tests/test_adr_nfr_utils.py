"""Unit-тесты ADR.02: извлечение ADR, НФТ, промпт, парсер, цикл LLM."""

from __future__ import annotations

import asyncio

from src_fitness_functions.sdk.adr_nfr_utils import (
    analyze_adr_nfr_workspace,
    build_adr_nfr_prompt,
    extract_adr_records,
    normalize_nfrs,
    parse_adr_nfr_response,
)
from src_fitness_functions.sdk.adr_utils import analyze_adr_workspace


WORKSPACE = {
    "documentation": {
        "decisions": [
            {
                "id": "ADR-1",
                "title": "Кэширование",
                "status": "Accepted",
                "content": "Используем Redis для кэша.",
            },
            {
                "id": "ADR-2",
                "title": "Без описания",
                "status": "Proposed",
            },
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
                "id": 10,
                "code": "PAT-1",
                "name": "Кэширование",
                "description": "Кэш на чтение",
                "rule": "cache",
                "isAntiPattern": False,
            }
        ],
    }
]


class FakeLLM:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    async def acomplete(self, *, system_prompt, user_prompt, prompt_name="adr_nfr"):
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "prompt_name": prompt_name,
            }
        )
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def _run(coro):
    return asyncio.run(coro)


def test_extract_adr_records_and_adr01_unchanged():
    records = extract_adr_records(WORKSPACE)
    assert records[0] == {
        "code": "ADR-1",
        "name": "Кэширование",
        "status": "Accepted",
        "content": "Используем Redis для кэша.",
    }
    assert records[1]["content"] == ""

    is_check, rows = analyze_adr_workspace(WORKSPACE)
    assert is_check is True
    assert rows[0] == {
        "code": "ADR-1",
        "name": "Кэширование",
        "status": "Accepted",
        "check": True,
    }
    assert "content" not in rows[0]


def test_normalize_nfrs_fallback_dedup_and_patterns():
    raw = [
        NFRS[0],
        {"code": "NFR-1", "name": "Дубль"},
        {"id": 2, "name": "Без кода, есть id"},
        {"name": "Совсем без идентификатора"},
    ]
    assert normalize_nfrs(raw) == [
        {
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
        },
        {
            "code": "2",
            "name": "Без кода, есть id",
            "description": "",
            "patterns": [],
        },
    ]


def test_build_prompt_contains_adr_and_nfr_data():
    system, user = build_adr_nfr_prompt("CMDB", extract_adr_records(WORKSPACE)[0], NFRS)
    assert "ADR-1" in user
    assert "Используем Redis" in user
    assert "NFR-1" in user
    assert "Производительность" in user
    assert "PAT-1" in user
    assert "cache" in user
    assert "implemented" in user
    assert "JSON" in system


def test_parse_plain_and_fenced_and_bare():
    allowed = {"NFR-1"}
    assert parse_adr_nfr_response(
        '{"implemented":[{"nfr_code":"NFR-1","implementation":"ok"}]}', allowed
    ) == [{"nfr_code": "NFR-1", "implementation": "ok"}]
    assert parse_adr_nfr_response(
        '```json\n{"implemented":[{"nfr_code":"NFR-1","implementation":"ok"}]}\n```',
        allowed,
    ) == [{"nfr_code": "NFR-1", "implementation": "ok"}]
    assert parse_adr_nfr_response(
        '[{"nfr_code":"NFR-1","implementation":"ok"}]', allowed
    ) == [{"nfr_code": "NFR-1", "implementation": "ok"}]


def test_parse_repairs_truncated_json():
    text = '{"implemented":[{"nfr_code":"NFR-1","implementation":"ok"'
    assert parse_adr_nfr_response(text, {"NFR-1"}) == [
        {"nfr_code": "NFR-1", "implementation": "ok"}
    ]


def test_parse_filters_unknown_duplicates_and_empty():
    text = (
        '{"implemented":['
        '{"nfr_code":"NFR-1","implementation":"first"},'
        '{"nfr_code":"nfr-1","implementation":"dup"},'
        '{"nfr_code":"UNKNOWN","implementation":"x"},'
        '{"nfr_code":"NFR-1","implementation":""}'
        "]}"
    )
    assert parse_adr_nfr_response(text, {"NFR-1"}) == [
        {"nfr_code": "NFR-1", "implementation": "first"}
    ]


def test_parse_accepts_wrapped_lists_and_malformed():
    allowed = {"NFR-1"}
    for key in ("items", "results", "data"):
        text = (
            '{"' + key + '":[{"nfr_code":"NFR-1","implementation":"ok"}]}'
        )
        assert parse_adr_nfr_response(text, allowed)[0]["nfr_code"] == "NFR-1"
    assert parse_adr_nfr_response("not json at all", allowed) == []


def test_analyze_one_call_per_adr_and_row_shape():
    llm = FakeLLM(
        [
            '{"implemented":[{"nfr_code":"NFR-1","implementation":"Через Redis"}]}',
            '{"implemented":[]}',
        ]
    )
    rows, errors = _run(
        analyze_adr_nfr_workspace(WORKSPACE, "CMDB", nfrs=NFRS, llm=llm)
    )
    assert errors == []
    assert len(llm.calls) == 2
    assert llm.calls[0]["prompt_name"] == "adr02:ADR-1"
    assert rows == [
        {
            "adr_code": "ADR-1",
            "adr_name": "Кэширование",
            "nfr_code": "NFR-1",
            "nfr_name": "Производительность",
            "check": "True",
            "implementation": "Через Redis",
        },
    ]


def test_analyze_no_matches_returns_no_rows():
    llm = FakeLLM(['{"implemented":[]}', '{"implemented":[]}'])
    rows, errors = _run(
        analyze_adr_nfr_workspace(WORKSPACE, "CMDB", nfrs=NFRS, llm=llm)
    )
    assert errors == []
    assert rows == []


def test_analyze_no_nfrs_makes_no_calls():
    llm = FakeLLM([])
    assert _run(
        analyze_adr_nfr_workspace(WORKSPACE, "CMDB", nfrs=[], llm=llm)
    ) == ([], [])
    assert llm.calls == []


def test_analyze_one_failed_adr_does_not_break_other():
    llm = FakeLLM(
        [
            RuntimeError("llm down"),
            '{"implemented":[{"nfr_code":"NFR-1","implementation":"ok"}]}',
        ]
    )
    rows, errors = _run(
        analyze_adr_nfr_workspace(WORKSPACE, "CMDB", nfrs=NFRS, llm=llm)
    )
    assert [row["adr_code"] for row in rows] == ["ADR-2"]
    assert errors == [
        {
            "adr_code": "ADR-1",
            "adr_name": "Кэширование",
            "check": "False",
            "reason": "llm down",
        }
    ]


def test_analyze_respects_max_adrs():
    llm = FakeLLM(['{"implemented":[]}'])
    _run(
        analyze_adr_nfr_workspace(
            WORKSPACE, "CMDB", nfrs=NFRS, llm=llm, max_adrs=1
        )
    )
    assert len(llm.calls) == 1
