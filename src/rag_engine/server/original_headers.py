"""원본 응답의 머리(admin 명세 "원본 내기").

올린 파일은 누가 무엇을 보냈는지 모르므로, 브라우저가 그 응답을 페이지로 그리거나 스크립트로 돌릴
길을 닫는다. 형식과 상관없이 `attachment`로 내고 `nosniff`를 붙이며 캐시하지 않는다.
`Content-Type`은 PDF만 `application/pdf`이고 그 밖은 `application/octet-stream`이다.

파일 이름은 키에 무엇이 들었든 머리 한 줄을 깨지 못하게 낸다. 키는 수집 API를 부르는 쪽이 정한
글이다. 키의 마지막 토막에서 제어 문자(줄바꿈 포함)를 빼고, `filename*=UTF-8''` 뒤에 퍼센트
인코딩으로 적는다(RFC 6266이 RFC 5987의 인코딩으로 정한 꼴이다). 그 꼴을 읽지 못하는 쪽을 위한
`filename=`에는 따옴표, 역빗금, ASCII가 아닌 글자를 `_`로 바꾼 이름을 `filename*=`보다 앞에 적는다.
"""

import unicodedata
from typing import Final
from urllib.parse import quote

from rag_engine.domain.media_types import PDF_MIME

PDF_CONTENT_TYPE: Final = "application/pdf"
OCTET_STREAM: Final = "application/octet-stream"
_FALLBACK_NAME: Final = "original"


def file_name_of(key: str) -> str:
    """키의 마지막 토막에서 제어 문자를 뺀 이름. 비면 `original`이다."""
    last = key.rsplit("/", 1)[-1]
    cleaned = "".join(char for char in last if unicodedata.category(char) != "Cc")
    return cleaned or _FALLBACK_NAME


def _ascii_fallback(name: str) -> str:
    return "".join("_" if char in {'"', "\\"} or not char.isascii() else char for char in name)


def content_disposition(key: str) -> str:
    name = file_name_of(key)
    plain = _ascii_fallback(name)
    encoded = quote(name, safe="")
    return f"attachment; filename=\"{plain}\"; filename*=UTF-8''{encoded}"


def original_headers(key: str, mime: str) -> dict[str, str]:
    """`mime`은 문서의 형식이다. PDF만 `application/pdf`로 내고 그 밖은 모두 `octet-stream`이다."""
    return {
        "Content-Disposition": content_disposition(key),
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, no-store",
        "Content-Type": PDF_CONTENT_TYPE if mime == PDF_MIME else OCTET_STREAM,
    }
