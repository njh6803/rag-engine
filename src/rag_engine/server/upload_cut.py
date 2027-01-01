"""문서 넣기의 본문이 너무 크면 다 받기 전에 끊는다(release-0-1 명세 "상한을 넘는 파일을 받다가
끊는다").

FastAPI는 의존성을 돌리기 전에 폼을 다 읽는다(1MiB를 넘는 파일은 임시 파일에 쓴다). 그래서 이
확인은 의존성이 아니라 본문을 읽는 통로(`receive`)를 감싸는 라우트 클래스로 짓는다. 라우트는 인증
미들웨어 뒤에 서므로 인증이 없는 요청과 `reader` 토큰은 이 확인 전에 401과 403을 받는다. 역할마다의
권한은 본문을 읽은 뒤의 의존성이 본다(지금 문서 넣기에서 그 의존성이 거절하는 계정은 없다).

끊는 자리는 파일 상한에 1MiB를 더한 값이다. 1MiB는 파일과 함께 보내는 나머지 칸의 몫이고 관리자
페이지의 중계가 두는 여유와 같다. 요청이 스스로 적은 길이가 끊는 자리를 넘으면 본문을 읽지 않고
거절하고, 길이를 적지 않은 요청은 받은 양을 세다 넘는 순간 거절한다. 파일이 상한을 넘어도 요청
전체가 끊는 자리 안이면 다 받는다. 그때는 이름 확인(`check_request_names`)이 먼저라 이름이 어긋난
요청은 422이고, 그 밖에는 처리기가 파일의 크기로 413을 낸다.
"""

from collections.abc import Callable, Coroutine
from typing import Final, override

from fastapi import HTTPException, Request, Response
from fastapi.routing import APIRoute
from starlette.types import Message

from rag_engine.app.ingest import upload_too_large

_OTHER_FIELDS_BYTES: Final = 1024 * 1024


class _BodyOverCut(HTTPException):
    """본문을 읽다가 끊는 자리를 넘었다. FastAPI는 폼을 읽다 난 예외가 `HTTPException`이 아니면
    400 "There was an error parsing the body"로 바꾸므로, Problem Details로 옮기는 곳까지 그대로
    올라가려면 이 꼴이어야 한다."""

    def __init__(self) -> None:
        super().__init__(status_code=413)


def upload_cut_route(max_upload_bytes: int) -> type[APIRoute]:
    """파일 상한이 `max_upload_bytes`인 업로드 경로의 라우트 클래스."""
    cut_bytes = max_upload_bytes + _OTHER_FIELDS_BYTES

    class UploadCutRoute(APIRoute):
        @override
        def get_route_handler(self) -> Callable[[Request], Coroutine[object, object, Response]]:
            handle = super().get_route_handler()

            async def cut_oversized(request: Request) -> Response:
                declared = request.headers.get("content-length")
                if declared is not None and int(declared) > cut_bytes:
                    raise upload_too_large()
                received = 0

                async def counted() -> Message:
                    nonlocal received
                    message = await request.receive()
                    received += len(message.get("body", b""))
                    if received > cut_bytes:
                        raise _BodyOverCut
                    return message

                try:
                    return await handle(Request(request.scope, counted))
                except _BodyOverCut:
                    raise upload_too_large() from None

            return cut_oversized

    return UploadCutRoute
