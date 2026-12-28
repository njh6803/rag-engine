"""관련성 판정기의 설정 셋(티켓 search-eval 12, 명세 "LLM 관련성 판정", ADR 0019).

`RAG_JUDGE_URL`(끝점 주소), `RAG_JUDGE_MODEL`, `RAG_JUDGE_API_KEY`가 모두 있을 때만 판정기를
조립한다. 셋 모두 기본값이 없다. 모자라거나 틀렸을 때 알리는 것은 이름뿐이고 값은 싣지 않는다. 키는
비밀이라 설정 객체의 `repr`에도 싣지 않는다(원칙 V).

읽는 길은 둘이다. 평가 도구는 `read_judge_settings`에 환경 매핑을 건네고, 모자라면 빠진 이름을
알리고 끝난다. 이 길은 제품의 설정 객체(`Settings`)와 작업 폴더의 `.env`를 읽지 않는다(평가 도구의
환경 규칙과 같다). 제품의 서버와 작업자는 `installed_judge_settings`에 설정 객체를 건네고,
모자라거나 주소가 주소로 읽히지 않아도 판정기 없이 뜬다. 판정기의 설정 실수로 검색과 색인을 멈추지
않으려는 것이다(eval-screen 명세 "설정"). 주소에 그 서버가 있는지, 키가 맞는지는 여기서 보지
않는다. 판정을 돌릴 때 실패로 드러난다.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

import httpx

from rag_engine.adapters.log_format import log_event
from rag_engine.adapters.settings import Settings

logger = logging.getLogger(__name__)

URL_ENV: Final = "RAG_JUDGE_URL"
MODEL_ENV: Final = "RAG_JUDGE_MODEL"
API_KEY_ENV: Final = "RAG_JUDGE_API_KEY"
_NAMES: Final = (URL_ENV, MODEL_ENV, API_KEY_ENV)


class JudgeSettingsError(Exception):
    """판정기의 설정이 모자란 까닭. 메시지는 빠진 이름만 싣고 값은 싣지 않는다."""


@dataclass(frozen=True, slots=True)
class JudgeSettings:
    url: str
    model: str
    api_key: str = field(repr=False)


def read_judge_settings(environ: Mapping[str, str]) -> JudgeSettings:
    """셋이 모두 있으면 설정을 낸다. 비었거나 공백만 든 값은 없는 것으로 본다."""
    missing = [name for name in _NAMES if not environ.get(name, "").strip()]
    if missing:
        raise JudgeSettingsError(
            f"판정기의 설정이 모자란다. 셋이 모두 있어야 판정기를 조립한다: {', '.join(missing)}"
        )
    return JudgeSettings(
        url=environ[URL_ENV], model=environ[MODEL_ENV], api_key=environ[API_KEY_ENV]
    )


def installed_judge_settings(settings: Settings) -> JudgeSettings | None:
    """제품의 설정에 셋이 모두 있으면 판정기의 설정을 낸다. 하나도 없으면 판정기를 쓰지 않는
    설치라 조용히 `None`이다. 일부만 있거나 주소가 주소로 읽히지 않으면 `None`이고, 빠졌거나 틀린
    설정의 이름만 경고 한 줄로 남긴다. 서버와 작업자가 뜰 때 한 번씩 부른다."""
    url, model, key = settings.judge_url, settings.judge_model, settings.judge_api_key
    if url is not None and model is not None and key is not None:
        if not _reads_as_address(url):
            log_event(logger, "judge_settings_invalid", level=logging.WARNING, invalid=URL_ENV)
            return None
        return JudgeSettings(url=url, model=model, api_key=key.get_secret_value())
    missing = [name for name, value in zip(_NAMES, (url, model, key), strict=True) if value is None]
    if len(missing) < len(_NAMES):
        log_event(
            logger, "judge_settings_incomplete", level=logging.WARNING, missing=", ".join(missing)
        )
    return None


def _reads_as_address(url: str) -> bool:
    """`http`나 `https`로 시작하고 호스트가 있는 주소인지. 읽히지 않는 주소를 판정기에 건네면 만드는
    자리에서 예외가 올라와 작업자가 끝나고, 그 예외의 글에 주소 속 비밀번호가 실릴 수 있다. 그래서
    예외를 알리지 않고 여기서 버린다(원칙 V)."""
    try:
        parsed = httpx.URL(url)
        # 호스트 이름은 읽을 때 변환(IDNA)하므로 거절도 여기서 올라온다.
        return parsed.scheme in ("http", "https") and parsed.host != ""
    except (httpx.InvalidURL, UnicodeError):
        return False
