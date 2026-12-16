"""가장 최근 묶음을 너그럽게 읽는 규칙(diag-bundle 명세 "관리 API", "단위 시험").

관리 API의 목록 응답은 가장 최근 묶음의 점검 결과를 낸다. 그 묶음은 이 릴리스가 쓴 것만이 아니다.
칸이나 점검을 더한 다음 릴리스의 묶음도 있고, 티켓 사이의 dev가 쓴 점검이 일곱보다 적은 묶음도
있고, 사람이 폴더에 넣은 파일도 있을 수 있다. 그래서 읽는 쪽이 아는 만큼만 엄격하게 본다.

- 모르는 칸은 넘긴다. 점검의 `details`도 응답에 싣지 않으므로 읽지 않는다.
- 이름을 모르는 점검은 넘긴다. 이름을 아는 점검이 빠져 있어도 남은 점검으로 읽는다.
- `code`와 `message`는 글이면 받는다. 모르는 결과 코드도 그대로 보인다.
- 파일이 JSON이 아니거나, `format`이 1이 아니거나, `checks`가 목록이 아니거나, 이름을 아는 점검의
  `status`가 넷 밖이거나 `code`나 `message`가 글이 아니면 읽지 못한 것이라 `None`을 낸다.
"""

import json
from dataclasses import dataclass

from rag_engine.domain.diag_bundles import DIAG_BUNDLE_FORMAT
from rag_engine.domain.diag_checks import CheckName, CheckStatus
from rag_engine.domain.entities import JsonValue

_KNOWN_NAMES = frozenset(name.value for name in CheckName)


@dataclass(frozen=True, slots=True)
class ReadCheck:
    """읽은 점검 하나. 이름은 아는 점검의 이름이고 `code`는 모르는 결과 코드일 수 있어 글이다."""

    name: str
    status: CheckStatus
    code: str
    message: str


def read_checks(content: bytes) -> tuple[ReadCheck, ...] | None:
    """묶음 파일의 바이트에서 점검 결과를 읽는다. 읽지 못하면 `None`이다."""
    try:
        document: JsonValue = json.loads(content.decode("utf-8"))
    except (ValueError, RecursionError):
        # JSON 오류와 UTF-8 오류(UnicodeDecodeError)는 ValueError다. 깊게 중첩한 JSON은 파서가
        # 재귀 한도를 넘어 RecursionError를 던진다. 사람이 폴더에 넣은 파일일 수 있어 둘 다 읽지
        # 못한 파일로 센다.
        return None
    if not isinstance(document, dict):
        return None
    # `True == 1`이고 `1.0 == 1`이라 값만 견주면 참거짓과 실수가 지나간다.
    format_number = document.get("format")
    if type(format_number) is not int or format_number != DIAG_BUNDLE_FORMAT:
        return None
    entries = document.get("checks")
    if not isinstance(entries, list):
        return None
    checks: list[ReadCheck] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if not isinstance(name, str) or name not in _KNOWN_NAMES:
            continue
        check = _read_known_check(name, entry)
        if check is None:
            return None
        checks.append(check)
    return tuple(checks)


def _read_known_check(name: str, entry: dict[str, JsonValue]) -> ReadCheck | None:
    """이름을 아는 점검 하나의 모양을 본다. 틀리면 `None`이다."""
    status = entry.get("status")
    code = entry.get("code")
    message = entry.get("message")
    if not isinstance(status, str) or not isinstance(code, str) or not isinstance(message, str):
        return None
    try:
        parsed_status = CheckStatus(status)
    except ValueError:
        return None
    # JSON의 `\ud800` 같은 짝 없는 서로게이트는 파이썬 글로는 읽히지만 UTF-8로 쓸 수 없어, 그대로
    # 응답에 실으면 응답을 내보내다 500이 난다. 읽지 못한 파일로 센다.
    try:
        code.encode("utf-8")
        message.encode("utf-8")
    except UnicodeEncodeError:
        return None
    return ReadCheck(name=name, status=parsed_status, code=code, message=message)
