"""가장 최근 묶음을 너그럽게 읽는 규칙(diag-bundle 티켓 12, 명세 "관리 API", "단위 시험").

모르는 칸과 이름을 모르는 점검은 넘기고, 이름을 아는 점검이 빠져 있어도 남은 점검으로 읽는다.
파일이 JSON이 아니거나 `format`이 1이 아니거나 `checks`가 목록이 아니거나 이름을 아는 점검의
모양이 틀리면 읽지 못한 것이라 `None`이다.
"""

import json

import pytest

from rag_engine.domain.diag_bundle_reading import ReadCheck, read_checks
from rag_engine.domain.diag_checks import CheckStatus
from rag_engine.domain.entities import JsonValue


def _bytes(document: JsonValue) -> bytes:
    return json.dumps(document, ensure_ascii=False).encode("utf-8")


def _check(**fields: JsonValue) -> dict[str, JsonValue]:
    base: dict[str, JsonValue] = {
        "name": "database",
        "status": "ok",
        "code": "ok",
        "message": "연결됩니다.",
        "details": {"host": "postgres"},
    }
    return {**base, **fields}


def _bundle(*checks: JsonValue, **top: JsonValue) -> bytes:
    document: dict[str, JsonValue] = {
        "format": 1,
        "created_at": "2026-12-16T05:00:00Z",
        "created_via": "screen",
        "checks": list(checks),
        "release": ["rag-engine 0.1.0"],
    }
    return _bytes({**document, **top})


def test_온전한_묶음은_점검마다_이름과_상태와_코드와_글을_읽는다() -> None:
    assert read_checks(_bundle(_check())) == (
        ReadCheck(name="database", status=CheckStatus.OK, code="ok", message="연결됩니다."),
    )


def test_details와_모르는_칸은_넘긴다() -> None:
    content = _bundle(_check(extra="새 칸"), future={"x": 1})

    assert read_checks(content) == (
        ReadCheck(name="database", status=CheckStatus.OK, code="ok", message="연결됩니다."),
    )


def test_이름을_모르는_점검은_넘기고_아는_점검만_읽는다() -> None:
    content = _bundle(_check(name="새로운-점검", status="이상한-상태"), _check())

    assert read_checks(content) == (
        ReadCheck(name="database", status=CheckStatus.OK, code="ok", message="연결됩니다."),
    )


def test_이름이_글이_아니거나_점검이_객체가_아니면_이름을_모르는_점검으로_넘긴다() -> None:
    assert read_checks(_bundle(_check(name=7), "문자열", 3, None, [1])) == ()


def test_이름을_아는_점검이_빠져도_남은_점검으로_읽고_점검이_하나도_없어도_빈_목록이다() -> None:
    assert read_checks(_bundle()) == ()


def test_모르는_결과_코드도_글이면_그대로_받는다() -> None:
    content = _bundle(_check(status="problem", code="다음-릴리스의-코드", message="새 문장"))

    assert read_checks(content) == (
        ReadCheck(
            name="database",
            status=CheckStatus.PROBLEM,
            code="다음-릴리스의-코드",
            message="새 문장",
        ),
    )


@pytest.mark.parametrize("status", ["ok", "problem", "unchecked", "unused"])
def test_상태_넷은_모두_받는다(status: str) -> None:
    checks = read_checks(_bundle(_check(status=status)))

    assert checks is not None
    assert checks[0].status == CheckStatus(status)


@pytest.mark.parametrize(
    "content",
    [
        pytest.param(b"", id="빈파일"),
        pytest.param("{ 깨진 json".encode(), id="json이아님"),
        pytest.param(b"\xff\xfe\x00", id="utf8이아님"),
        pytest.param(b"[" * 100_000 + b"]" * 100_000, id="너무깊은중첩"),
        pytest.param(
            b'{"format": 1, "checks": ' + b"[" * 100_000 + b"]" * 100_000 + b"}",
            id="checks안의너무깊은중첩",
        ),
        pytest.param(b"[1, 2]", id="최상위가목록"),
        pytest.param('"문자열"'.encode(), id="최상위가글"),
        pytest.param(_bundle(format=2), id="format2"),
        pytest.param(_bundle(format=0), id="format0"),
        pytest.param(_bundle(format=True), id="format이참거짓"),
        pytest.param(_bundle(format=1.0), id="format이실수"),
        pytest.param(_bundle(format="1"), id="format이글"),
        pytest.param(_bytes({"created_at": "x", "checks": []}), id="format없음"),
        pytest.param(_bytes({"format": 1}), id="checks없음"),
        pytest.param(_bundle(checks={"database": {}}), id="checks가객체"),
        pytest.param(_bundle(checks="없음"), id="checks가글"),
        pytest.param(_bundle(checks=None), id="checks가null"),
        # 기본 `ensure_ascii`는 서로게이트를 `\ud800` 이스케이프로 쓴다. 파이썬 글로는 읽히지만
        # UTF-8로 쓸 수 없는 글이라, 그대로 응답에 실으면 응답을 내보내다 500이 난다.
        pytest.param(
            json.dumps({"format": 1, "checks": [_check(message="\ud800")]}).encode(),
            id="message에짝없는서로게이트",
        ),
        pytest.param(
            json.dumps({"format": 1, "checks": [_check(code="\udfff")]}).encode(),
            id="code에짝없는서로게이트",
        ),
    ],
)
def test_읽을_수_없는_파일은_None이다(content: bytes) -> None:
    checks = read_checks(content)

    assert checks is None, f"읽지 못해야 할 파일을 읽었다: {content[:40]!r}"


@pytest.mark.parametrize(
    "broken",
    [
        pytest.param({"status": "fine"}, id="status가넷밖"),
        pytest.param({"status": 1}, id="status가숫자"),
        pytest.param({"status": None}, id="status가null"),
        pytest.param({"code": 7}, id="code가숫자"),
        pytest.param({"code": None}, id="code가null"),
        pytest.param({"message": 7}, id="message가숫자"),
        pytest.param({"message": ["a"]}, id="message가목록"),
    ],
)
def test_이름을_아는_점검의_모양이_틀리면_None이다(broken: dict[str, JsonValue]) -> None:
    assert read_checks(_bundle(_check(**broken))) is None


@pytest.mark.parametrize("missing", ["status", "code", "message"])
def test_이름을_아는_점검에_필요한_칸이_없으면_None이다(missing: str) -> None:
    check = _check()
    del check[missing]

    assert read_checks(_bundle(check)) is None


def test_이름을_모르는_점검의_모양이_틀려도_넘기고_읽는다() -> None:
    broken_unknown = _check(name="모르는-점검", status=5, code=None, message=[])

    assert read_checks(_bundle(broken_unknown, _check())) == (
        ReadCheck(name="database", status=CheckStatus.OK, code="ok", message="연결됩니다."),
    )
