"""판정기의 설정 셋(티켓 search-eval 12, 명세 "LLM 관련성 판정", 티켓 eval-screen 22).

셋 모두 기본값이 없다. 모두 있을 때만 조립하고 일부만 있거나 없으면 빠진 이름만 알린다. 값은 오류
문장에도 로그에도 객체의 repr에도 싣지 않는다(원칙 V, 키는 비밀이다). 평가 도구는 환경 매핑에서
읽고, 제품의 서버와 작업자는 설정 객체에서 읽는다.
"""

import json
import logging
from collections.abc import Callable, Mapping
from itertools import combinations

import pytest

from rag_engine.adapters.judge_settings import (
    API_KEY_ENV,
    MODEL_ENV,
    URL_ENV,
    JudgeSettings,
    JudgeSettingsError,
    installed_judge_settings,
    read_judge_settings,
)
from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.adapters.settings import Settings

FULL = {URL_ENV: "http://127.0.0.1:9", MODEL_ENV: "claude-opus-5-5", API_KEY_ENV: "sk-secret"}
FIELDS = {URL_ENV: "judge_url", MODEL_ENV: "judge_model", API_KEY_ENV: "judge_api_key"}
PARTIAL = [names for count in (1, 2) for names in combinations(FULL, count)]


def _installed(make_settings: Callable[..., Settings], environ: Mapping[str, str]) -> Settings:
    """그 이름들만 적은 설치의 설정 객체. 데이터베이스에는 붙지 않는다."""
    fields = {FIELDS[name]: value for name, value in environ.items()}
    return make_settings("postgresql://u:p@db:5432/rag", **fields)


def test_셋이_모두_있으면_설정을_낸다() -> None:
    assert read_judge_settings(FULL) == JudgeSettings(
        url="http://127.0.0.1:9", model="claude-opus-5-5", api_key="sk-secret"
    )


def test_이름은_명세가_정한_셋이다() -> None:
    assert (URL_ENV, MODEL_ENV, API_KEY_ENV) == (
        "RAG_JUDGE_URL",
        "RAG_JUDGE_MODEL",
        "RAG_JUDGE_API_KEY",
    )


@pytest.mark.parametrize("missing", [URL_ENV, MODEL_ENV, API_KEY_ENV])
def test_일부가_빠지면_빠진_이름만_알리고_값은_싣지_않는다(missing: str) -> None:
    environ = {name: value for name, value in FULL.items() if name != missing}

    with pytest.raises(JudgeSettingsError) as caught:
        read_judge_settings(environ)

    message = str(caught.value)
    assert missing in message
    assert all(name not in message for name in FULL if name != missing)
    assert all(value not in message for value in FULL.values())


def test_모두_없으면_세_이름을_모두_알린다() -> None:
    with pytest.raises(JudgeSettingsError) as caught:
        read_judge_settings({})

    assert all(name in str(caught.value) for name in FULL)


@pytest.mark.parametrize("blank", ["", "  "])
def test_빈_값은_없는_것으로_본다(blank: str) -> None:
    with pytest.raises(JudgeSettingsError, match=API_KEY_ENV):
        read_judge_settings({**FULL, API_KEY_ENV: blank})


def test_설정의_repr에는_키가_없다() -> None:
    settings = read_judge_settings(FULL)

    assert "sk-secret" not in repr(settings)
    assert "sk-secret" not in str(settings)


def test_제품의_설정에_셋이_모두_있으면_판정기의_설정을_내고_로그를_남기지_않는다(
    make_settings: Callable[..., Settings], caplog: pytest.LogCaptureFixture
) -> None:
    found = installed_judge_settings(_installed(make_settings, FULL))

    assert found == read_judge_settings(FULL)
    assert caplog.records == []


def test_제품의_설정에_하나도_없으면_판정기가_없는_설치이고_로그를_남기지_않는다(
    make_settings: Callable[..., Settings], caplog: pytest.LogCaptureFixture
) -> None:
    assert installed_judge_settings(_installed(make_settings, {})) is None
    assert caplog.records == []


@pytest.mark.parametrize("missing", PARTIAL, ids=["+".join(names) for names in PARTIAL])
def test_제품의_설정에_일부만_있으면_판정기가_없고_빠진_이름만_경고_한_줄로_남긴다(
    make_settings: Callable[..., Settings],
    caplog: pytest.LogCaptureFixture,
    missing: tuple[str, ...],
) -> None:
    given = {name: value for name, value in FULL.items() if name not in missing}

    found = installed_judge_settings(_installed(make_settings, given))

    assert found is None
    (record,) = caplog.records
    line = JsonLinesFormatter().format(record)
    assert record.levelno == logging.WARNING
    assert json.loads(line)["event"] == "judge_settings_incomplete"
    assert json.loads(line)["missing"] == ", ".join(missing)
    assert all(value not in line for value in FULL.values())


@pytest.mark.parametrize(
    "address",
    [
        "https://llm.example.org:SECRET-PORT",
        "https://judge:SECRET-PASSWORD/x@llm.example.org",
        "https://[::SECRET]",
        "https://xn--",
        "https://",
        "llm.example.org/SECRET",
        "ftp://llm.example.org/SECRET",
    ],
)
def test_제품의_설정에_든_주소가_주소로_읽히지_않으면_판정기가_없고_이름만_경고_한_줄로_남긴다(
    make_settings: Callable[..., Settings], caplog: pytest.LogCaptureFixture, address: str
) -> None:
    found = installed_judge_settings(_installed(make_settings, {**FULL, URL_ENV: address}))

    assert found is None
    (record,) = caplog.records
    line = JsonLinesFormatter().format(record)
    assert record.levelno == logging.WARNING
    assert json.loads(line)["event"] == "judge_settings_invalid"
    assert json.loads(line)["invalid"] == URL_ENV
    assert "SECRET" not in line
    assert all(value not in line for value in (address, FULL[MODEL_ENV], FULL[API_KEY_ENV]))
