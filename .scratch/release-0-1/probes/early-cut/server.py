"""`run.py`가 서버 이미지의 컨테이너 안에서 띄우는 대역 서버. 손으로 치지 않는다.

문서 넣기의 경로 처리기와 같은 꼴로 파일을 받고, 다 받은 뒤에 크기를 보고 413을 낸다. 주소의 끝이
크기를 언제 보는지를 고른다.

- `now`: 제품과 같다. 본문을 끝까지 받은 뒤에만 본다.
- `length`: 본문을 읽기 전에 `Content-Length` 머리가 상한과 1MiB를 더한 값을 넘는지 본다.
- `both`: `length`에 더해, 받는 바이트를 세다가 같은 값을 넘는 순간 읽기를 그만둔다.

`/api/v1/ingest/seen`은 앞 요청에서 앱에 닿은 본문의 바이트와 `/tmp`를 가장 많이 쓴 때의 바이트를
낸다.
"""

import shutil
from typing import Annotated, Final

import uvicorn
from fastapi import FastAPI, File, HTTPException, UploadFile
from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MIB: Final = 1024 * 1024
LIMIT: Final = 100 * MIB
CUT: Final = LIMIT + MIB
REFUSED: Final = "업로드가 크기 상한을 넘었다"


class Meter:
    def __init__(self) -> None:
        self.received = 0
        self.tmp_peak = 0


meter = Meter()
app = FastAPI()


@app.get("/api/v1/ingest/seen")
async def seen() -> dict[str, int]:
    return {"received": meter.received, "tmp_peak": meter.tmp_peak}


@app.post("/api/v1/ingest/{way}")
async def ingest(way: str, file: Annotated[UploadFile, File()]) -> dict[str, str | int | None]:
    if file.size is not None and file.size > LIMIT:
        raise HTTPException(413, REFUSED)
    return {"way": way, "size": file.size}


class UploadGate:
    def __init__(self, inner: ASGIApp) -> None:
        self.inner = inner

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "POST":
            await self.inner(scope, receive, send)
            return
        way = str(scope["path"]).rsplit("/", 1)[-1]
        meter.received, meter.tmp_peak = 0, 0
        length = Headers(scope=scope).get("content-length")
        if way != "now" and length is not None and int(length) > CUT:
            await JSONResponse({"detail": REFUSED}, 413)(scope, receive, send)
            return

        async def counted() -> Message:
            message = await receive()
            meter.received += len(message.get("body", b""))
            meter.tmp_peak = max(meter.tmp_peak, shutil.disk_usage("/tmp").used)
            if way == "both" and meter.received > CUT:
                raise HTTPException(413, REFUSED)
            return message

        await self.inner(scope, counted, send)


if __name__ == "__main__":
    # 제품이 서버를 띄울 때 주는 값과 같다(`rag_engine.main`의 `serve`).
    uvicorn.run(
        UploadGate(app),
        host="0.0.0.0",
        port=8000,
        access_log=False,
        log_config=None,
        loop="asyncio:SelectorEventLoop",
    )
