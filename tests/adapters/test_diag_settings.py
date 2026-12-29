"""진단 묶음의 사실 칸 `settings`가 싣는 설정의 분류(diag-bundle 티켓 11, 명세 "사실 칸").

설정마다 "그대로 싣는다", "호스트와 포트만 싣는다", "싣지 않는다" 가운데 하나로 나뉘는지, 새 설정을
더하고 분류를 잊으면 떨어지는지, 기본값과 다른 값이 `changed`로 가려지는지, 호스트와 포트만 싣는
설정이 주소의 다른 부분을 내지 않는지, 환경 변수의 허용 목록이 어떻게 걸러지는지를 본다.
"""

import json
import os
from pathlib import Path

import pytest

from rag_engine.adapters.diag_settings import (
    SETTING_HANDLING,
    Handling,
    diag_settings_report,
)
from rag_engine.adapters.settings import Settings
from rag_engine.domain.diag_settings import (
    SOURCES_DIR_VARIABLE,
    SettingsReport,
    SettingValue,
    settings_document,
)

REQUIRED = {
    "RAG_DATABASE_URL": "postgresql+psycopg://rag:SECRET-PASSWORD@postgres:5432/ragdb",
    "RAG_DATA_DIR": "/data",
    "RAG_BACKUP_DIR": "/backups",
    "RAG_ALLOWED_HOSTS": "rag.example.org",
    "RAG_QDRANT_URL": "http://qdrant:6333",
    "RAG_QDRANT_API_KEY": "SECRET-QDRANT-KEY",
}
MARKER = "표지-ZXQ-비밀"


def _settings(monkeypatch: pytest.MonkeyPatch, **extra: str) -> Settings:
    """환경 변수를 `monkeypatch`로 두고 `.env`는 읽지 않은 설정. 이 PC의 `RAG_` 변수는 지운다."""
    for name in [name for name in os.environ if name.startswith("RAG_")]:
        monkeypatch.delenv(name)
    for name, value in {**REQUIRED, **extra}.items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)


def _values(report: SettingsReport) -> dict[str, SettingValue]:
    return {entry.name: entry for entry in report.values}


def _handled(handling: Handling) -> set[str]:
    return {name for name, kind in SETTING_HANDLING.items() if kind is handling}


# ------------------------------------------------ 분류


def test_설정의_모든_칸이_셋_가운데_하나로_분류돼_있다() -> None:
    # 새 설정을 더하고 분류를 잊으면 이 시험이 떨어진다(스토리 72).
    assert set(Settings.model_fields) == set(SETTING_HANDLING)
    assert set(SETTING_HANDLING.values()) <= set(Handling)


def test_분류는_명세의_목록과_같다() -> None:
    assert _handled(Handling.WITHHELD) == {
        "database_url",
        "pg_tools_prefix",
        "qdrant_api_key",
        "judge_api_key",
    }
    assert _handled(Handling.HOST_PORT) == {
        "default_embedding_url",
        "default_reranker_url",
        "admin_page_url",
        "qdrant_url",
        "judge_url",
    }
    assert len(_handled(Handling.VERBATIM)) == 44
    assert len(Settings.model_fields) == 53


def test_분류가_없는_설정은_싣지_않고_싣지_않은_이름에_든다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch)

    report = diag_settings_report(settings, {}, handling={"data_dir": Handling.VERBATIM})

    assert [entry.name for entry in report.values if entry.name != SOURCES_DIR_VARIABLE] == [
        "RAG_DATA_DIR"
    ]
    assert "RAG_BACKUP_DIR" in report.withheld
    assert "RAG_SEARCH_CANDIDATES" in report.withheld


def test_싣지_않는_설정은_값이_없고_이름만_싣지_않은_목록에_든다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch, RAG_PG_TOOLS_PREFIX=f'["{MARKER}"]')

    report = diag_settings_report(settings, {})

    assert report.withheld == (
        "RAG_DATABASE_URL",
        "RAG_JUDGE_API_KEY",
        "RAG_PG_TOOLS_PREFIX",
        "RAG_QDRANT_API_KEY",
    )
    assert "RAG_DATABASE_URL" not in _values(report)
    assert "RAG_PG_TOOLS_PREFIX" not in _values(report)
    text = json.dumps(settings_document(report), ensure_ascii=False)
    assert "SECRET-PASSWORD" not in text
    assert "SECRET-QDRANT-KEY" not in text
    assert MARKER not in text


def test_판정기의_설정은_모델을_그대로_주소는_호스트와_포트만_싣고_키는_이름만_싣는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(
        monkeypatch,
        RAG_JUDGE_URL=f"https://user:{MARKER}@llm.example.org/v1?token={MARKER}",
        RAG_JUDGE_MODEL="claude-test",
        RAG_JUDGE_API_KEY=MARKER,
    )

    report = diag_settings_report(settings, dict(os.environ))

    values = _values(report)
    assert values["RAG_JUDGE_URL"] == SettingValue(
        "RAG_JUDGE_URL", "llm.example.org:443", None, None
    )
    assert values["RAG_JUDGE_MODEL"] == SettingValue("RAG_JUDGE_MODEL", "claude-test", None, None)
    assert "RAG_JUDGE_API_KEY" in report.withheld
    text = json.dumps(settings_document(report), ensure_ascii=False)
    assert MARKER not in text


# ------------------------------------------------ 값과 기본값과 바꾼 여부


def test_기본값과_다른_값을_준_설정은_바꿨다고_적고_기본값을_함께_싣는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch, RAG_PARSE_TIMEOUT_SECONDS="30")

    entry = _values(diag_settings_report(settings, {}))["RAG_PARSE_TIMEOUT_SECONDS"]

    assert entry == SettingValue("RAG_PARSE_TIMEOUT_SECONDS", 30, 300, changed=True)


def test_기본값과_같은_값은_바꾸지_않았다고_적는다(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, RAG_PARSE_TIMEOUT_SECONDS="300")

    entry = _values(diag_settings_report(settings, {}))["RAG_PARSE_TIMEOUT_SECONDS"]

    assert entry == SettingValue("RAG_PARSE_TIMEOUT_SECONDS", 300, 300, changed=False)


def test_기본값이_없는_설정은_기본값과_바꿨는지가_null이다(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch)

    values = _values(diag_settings_report(settings, {}))

    assert values["RAG_DATA_DIR"] == SettingValue("RAG_DATA_DIR", "/data", None, None)
    assert values["RAG_ALLOWED_HOSTS"] == SettingValue(
        "RAG_ALLOWED_HOSTS", ["rag.example.org"], None, None
    )
    assert values["RAG_DIAG_DIR"] == SettingValue("RAG_DIAG_DIR", None, None, None)


def test_글자와_경로와_목록과_참거짓과_소수를_묶음의_글로_쓸_수_있는_값으로_싣는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(
        monkeypatch,
        RAG_DIAG_DIR="/diag",
        RAG_MCP_JSON_RESPONSE="true",
        RAG_JOB_BACKOFF_BASE_SECONDS="0.5",
    )

    values = _values(diag_settings_report(settings, {}))

    assert values["RAG_DIAG_DIR"].value == "/diag"
    assert values["RAG_MCP_JSON_RESPONSE"] == SettingValue(
        name="RAG_MCP_JSON_RESPONSE", value=True, default=False, changed=True
    )
    assert values["RAG_JOB_BACKOFF_BASE_SECONDS"].value == 0.5
    assert values["RAG_LOG_FORMAT"].value == "json"
    # 어떤 값도 `json.dumps`가 그대로 받는다(경로가 `Path` 그대로 남지 않는다).
    document = settings_document(diag_settings_report(settings, {}))
    assert json.loads(json.dumps(document, ensure_ascii=False)) == document
    assert Path("/diag").as_posix() == values["RAG_DIAG_DIR"].value


# ------------------------------------------------ 호스트와 포트만 싣는 설정


def test_주소에서_사용자_이름과_비밀번호와_경로와_질의_인자를_빼고_호스트와_포트만_싣는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(
        monkeypatch,
        RAG_DEFAULT_EMBEDDING_URL=f"http://user:{MARKER}@embedding:8080/path/x?token={MARKER}#f",
        RAG_DEFAULT_RERANKER_URL="https://reranker.example.org/v1",
        RAG_ADMIN_PAGE_URL="http://admin:3000",
        RAG_QDRANT_URL=f"https://u:{MARKER}@vectors.example.org:6333/x?k={MARKER}",
    )

    report = diag_settings_report(settings, {})

    values = _values(report)
    assert values["RAG_DEFAULT_EMBEDDING_URL"].value == "embedding:8080"
    assert values["RAG_DEFAULT_RERANKER_URL"].value == "reranker.example.org:443"
    assert values["RAG_ADMIN_PAGE_URL"].value == "admin:3000"
    assert values["RAG_QDRANT_URL"].value == "vectors.example.org:6333"
    assert MARKER not in json.dumps(settings_document(report), ensure_ascii=False)


def test_스킴의_기본_포트는_80과_443이다(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, RAG_DEFAULT_EMBEDDING_URL="http://embedding")

    assert _values(diag_settings_report(settings, {}))["RAG_DEFAULT_EMBEDDING_URL"].value == (
        "embedding:80"
    )


def test_포트를_0으로_적은_주소는_0을_그대로_싣고_스킴의_기본_포트로_바꾸지_않는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch, RAG_ADMIN_PAGE_URL="http://admin:0")

    entry = _values(diag_settings_report(settings, {}))["RAG_ADMIN_PAGE_URL"]

    assert entry.value == "admin:0"


def test_설정이_없으면_값이_null이다(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch)

    values = _values(diag_settings_report(settings, {}))

    for name in ("RAG_DEFAULT_EMBEDDING_URL", "RAG_DEFAULT_RERANKER_URL", "RAG_ADMIN_PAGE_URL"):
        assert values[name] == SettingValue(name, None, None, None)


@pytest.mark.parametrize(
    "address",
    [
        "not an address",
        "http://",
        "ftp://files.example.org",
        "http://rag:pa@ss@admin:3000",
        "http://rag:123/abc@db:80",
        "http://xn--a:1",
    ],
)
def test_주소로_읽히지_않거나_호스트를_믿을_수_없으면_값이_null이다(
    monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    settings = _settings(monkeypatch, RAG_ADMIN_PAGE_URL=address)

    entry = _values(diag_settings_report(settings, {}))["RAG_ADMIN_PAGE_URL"]

    assert entry.value is None


# ------------------------------------------------ 환경 변수의 허용 목록


def test_설정의_목록_밖에서는_RAG_SOURCES_DIR_하나만_그대로_싣는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch)
    environ = {
        "RAG_SOURCES_DIR": "/mnt/sources",
        "RAG_EVAL_DATABASE_URL": f"postgresql://x:{MARKER}@db/eval",
        "RAG_JUDGE_API_KEY": MARKER,
        "AWS_SECRET_ACCESS_KEY": MARKER,
        "HOME": "/root",
    }

    report = diag_settings_report(settings, environ)

    assert _values(report)[SOURCES_DIR_VARIABLE] == SettingValue(
        SOURCES_DIR_VARIABLE, "/mnt/sources", None, None
    )
    assert MARKER not in json.dumps(settings_document(report), ensure_ascii=False)
    assert {entry.name for entry in report.values} == {
        *(
            f"RAG_{name.upper()}"
            for name in _handled(Handling.VERBATIM) | _handled(Handling.HOST_PORT)
        ),
        SOURCES_DIR_VARIABLE,
    }


def test_RAG_SOURCES_DIR이_없거나_비어_있으면_값이_null이다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(monkeypatch)

    for environ in ({}, {"RAG_SOURCES_DIR": ""}):
        entry = _values(diag_settings_report(settings, environ))[SOURCES_DIR_VARIABLE]
        assert entry == SettingValue(SOURCES_DIR_VARIABLE, None, None, None)


# ------------------------------------------------ 묶음의 글


def test_묶음의_글은_이름_차례로_값과_싣지_않은_이름을_적는다() -> None:
    report = SettingsReport(
        values=(
            SettingValue("RAG_B", 2, 1, changed=True),
            SettingValue("RAG_A", "x", None, None),
        ),
        withheld=("RAG_Z", "RAG_A", "RAG_C"),
    )

    assert settings_document(report) == {
        "values": [
            {"name": "RAG_A", "value": "x", "default": None, "changed": None},
            {"name": "RAG_B", "value": 2, "default": 1, "changed": True},
        ],
        "withheld": ["RAG_A", "RAG_C", "RAG_Z"],
    }
