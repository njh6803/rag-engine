"""다른 서비스에 닿아 보는 일이 돌려주는 값(diag-bundle 명세 "닿지 못함의 갈래").

진단 묶음의 점검 넷(데이터베이스 연결, 임베딩 서버, 리랭커, 관리자 페이지 컨테이너)이 함께 쓴다.
닿지 못한 까닭은 갈래 하나로 적는다. 갈래는 예외의 글이 아니라 세 단계(이름 풀기, TCP 연결, 요청)
가운데 어디서 막혔는지로 정한다. 같은 연결 거부가 라이브러리마다 다른 글로 났기 때문이다. 묶음에
싣는 것은 갈래, 호스트와 포트, HTTP 상태 코드뿐이다. 예외의 글, 주소의 사용자 이름, 비밀번호, 경로,
질의 인자는 싣지 않는다(원칙 V).
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

# 닿아 보는 한 번의 한도(초). 이름 풀기까지 넣어 바깥에서 건다(명세 "점검의 한도").
REACH_LIMIT_SECONDS: Final = 5.0


class UnreachableReason(StrEnum):
    """닿지 못한 까닭의 닫힌 목록 여섯. 묶음의 `stage` 값이 된다."""

    NAME_NOT_FOUND = "name_not_found"  # 호스트 이름을 주소로 풀지 못했다
    REFUSED = "refused"  # TCP 연결이 거부됐다
    TIMEOUT = "timeout"  # 어느 단계에서든 한도가 지났다
    BAD_STATUS = "bad_status"  # 200이 아닌 답을 받았다. HTTP 점검만 낸다
    REJECTED = "rejected"  # TCP 연결 뒤의 접속이나 질의가 실패했다. 데이터베이스 점검만 낸다
    OTHER = "other"  # 위 다섯에 없는 실패


@dataclass(frozen=True, slots=True)
class ReachResult:
    """닿아 본 결과. `reason`이 `None`이면 닿았다(HTTP는 200, 데이터베이스는 `SELECT 1`이 돌았다).

    `host`와 `port`는 대상 주소에서 읽은 값이다. 주소를 읽지 못해 호스트를 알 수 없으면 빈 글자와
    0이다. `status`는 HTTP 답을 받았을 때만 든다. 이 값 밖의 것은 돌려주지 않는다."""

    reason: UnreachableReason | None
    host: str
    port: int
    status: int | None = None
