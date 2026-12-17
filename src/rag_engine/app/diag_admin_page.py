"""진단 묶음의 관리자 페이지 컨테이너 점검(diag-bundle 명세 "점검과 결과 코드", "원인 문장").

서버 컨테이너에서 관리자 페이지 컨테이너의 로그인 화면(`<주소>/login`)에 GET을 보내 200이면
정상이다. 3xx는 따라가지 않는다(닿아 보는 포트가 따라가지 않는다). 데이터베이스를 읽지 않으므로
다른 점검을 기다리지 않고 처음부터 함께 돈다. 주소는 설정 `RAG_ADMIN_PAGE_URL`이고 없으면
`not_configured`다. 주소는 끝의 `/`만 떼고 `/login`을 글자로 이어 붙인다. 그래서 주소에 질의나
조각이 있거나 이미 `/login`으로 끝나면 그 뒤에 이어 붙은 주소로 닿으려 한다. 설정에는 주소만 적는
약속이다.

묶음과 문장에는 주소의 호스트와 포트만 싣는다. 사용자 이름, 비밀번호, 경로, 질의 인자는 싣지
않는다(원칙 V).
"""

from rag_engine.domain.diag_checks import (
    CheckName,
    CheckResult,
    ResultCode,
    cause_sentence,
    reportable_host,
    status_of,
)
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.ports import ServiceReach

LOGIN_PATH = "/login"


async def check_admin_page(reach: ServiceReach, url: str | None, *, limit: float) -> CheckResult:
    """관리자 페이지 컨테이너 점검. `url`은 설정의 주소이고 `limit`(초)은 닿아 보는 한도다."""
    base = (url or "").strip().rstrip("/")
    if not base:
        code = ResultCode.NOT_CONFIGURED
        return CheckResult(
            name=CheckName.ADMIN_PAGE,
            status=status_of(code),
            code=code,
            message=cause_sentence(code, check=CheckName.ADMIN_PAGE),
            details={},
        )
    reached = await reach.reach_http(f"{base}{LOGIN_PATH}", limit=limit)
    # 호스트를 싣지 못하는 주소는 비밀번호의 일부가 호스트와 포트로 읽힌 것일 수 있다. 호스트를
    # 알 수 없을 때의 약속인 빈 글자와 0을 따라 포트도 0으로 닫는다.
    host = reportable_host(reached.host, url=base)
    port = reached.port if host else 0
    details: dict[str, JsonValue] = {
        "host": host,
        "port": port,
        "stage": None if reached.reason is None else reached.reason.value,
        "http_status": reached.status,
    }
    code = ResultCode.OK if reached.reason is None else ResultCode.ADMIN_PAGE_UNREACHABLE
    return CheckResult(
        name=CheckName.ADMIN_PAGE,
        status=status_of(code),
        code=code,
        message=cause_sentence(
            code,
            host=host,
            port=port,
            reason=reached.reason,
            http_status=reached.status,
        ),
        details=details,
    )
