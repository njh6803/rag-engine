"""원천 폴더 점검의 이름과 결과 코드와 원인 문장(diag-bundle 티켓 09, 명세 "점검과 결과 코드",
"원인 문장").

표는 `domain/diag_checks.py`에 있고 이 파일은 원천 폴더의 다섯 줄을 본다. 모든 코드와 갈래와
한도의 조합을 도는 시험(`test_diag_checks.py`)이 문장을 빠뜨린 코드를 따로 잡는다.
"""

import pytest

from rag_engine.domain.diag_checks import (
    CHECK_SCREEN_NAMES,
    CheckName,
    ResultCode,
    cause_sentence,
)

SOURCE_PROBLEM_CODES = (
    ResultCode.SOURCE_UNREADABLE,
    ResultCode.SOURCE_PATH_REJECTED,
    ResultCode.CONNECTOR_UNAVAILABLE,
    ResultCode.CONNECTOR_ERROR,
    ResultCode.SOURCE_SYNC_UNREADABLE,
)


def test_원천_폴더_점검의_이름과_화면_이름이_있다() -> None:
    assert CheckName.SOURCES.value == "sources"
    assert CHECK_SCREEN_NAMES[CheckName.SOURCES] == "원천 폴더"


def test_원천_폴더_결과_코드의_글자는_연결_확인의_사유_코드와_같다() -> None:
    assert ResultCode.SOURCE_UNREADABLE.value == "source_unreadable"
    assert ResultCode.SOURCE_PATH_REJECTED.value == "source_path_rejected"
    assert ResultCode.CONNECTOR_UNAVAILABLE.value == "connector_unavailable"
    assert ResultCode.CONNECTOR_ERROR.value == "connector_error"
    assert ResultCode.SOURCE_SYNC_UNREADABLE.value == "source_sync_unreadable"


@pytest.mark.parametrize(
    ("code", "sentence"),
    [
        (
            ResultCode.SOURCE_UNREADABLE,
            "원천 docs의 폴더를 읽을 수 없습니다. 공유 폴더가 서버와 작업자에 붙었는지 보세요.",
        ),
        (
            ResultCode.SOURCE_PATH_REJECTED,
            "원천 docs의 폴더가 허용된 자리 밖을 가리킵니다. 원천 화면에서 폴더를 고치세요.",
        ),
        (
            ResultCode.CONNECTOR_UNAVAILABLE,
            "원천 docs이 쓰는 커넥터를 이 서버에서 쓸 수 없습니다. 커넥터가 설치돼 있는지 보세요.",
        ),
        (
            ResultCode.CONNECTOR_ERROR,
            "원천 docs의 커넥터가 연결 확인에서 오류를 냈습니다."
            " `docker compose logs --tail 200 server`를 보세요.",
        ),
        (
            ResultCode.SOURCE_SYNC_UNREADABLE,
            "원천 docs의 폴더는 지금 서버에서 읽히지만, 가장 최근 동기화가 폴더를 읽지 못해"
            " 실패했습니다. 폴더가 비어 있지 않은지와 작업자 컨테이너에도 붙었는지 보고"
            " 동기화를 다시 시작하세요.",
        ),
    ],
)
def test_원천_폴더_점검의_다섯_코드는_표의_문장을_짓는다(code: ResultCode, sentence: str) -> None:
    assert cause_sentence(code, sources=["docs"]) == sentence


def test_원천이_여럿이면_이름_차례로_셋까지_잇고_외_N개를_붙인다() -> None:
    sentence = cause_sentence(ResultCode.SOURCE_UNREADABLE, sources=["e", "c", "a", "d", "b"])

    assert sentence == (
        "원천 a, b, c 외 2개의 폴더를 읽을 수 없습니다."
        " 공유 폴더가 서버와 작업자에 붙었는지 보세요."
    )


@pytest.mark.parametrize("code", SOURCE_PROBLEM_CODES)
def test_원천의_이름이_없으면_원천_폴더_문장을_짓지_않는다(code: ResultCode) -> None:
    with pytest.raises(ValueError, match="원천"):
        cause_sentence(code)


@pytest.mark.parametrize("code", SOURCE_PROBLEM_CODES)
def test_원천_폴더_문장에_폴더_경로를_넣지_않는다(code: ResultCode) -> None:
    sentence = cause_sentence(code, sources=["docs"])

    assert "/" not in sentence.replace("`docker compose logs --tail 200 server`", "")
