"""문서의 원본을 내는 유스케이스(admin 명세 "원본 내기", 스토리 38~40).

밀어 넣는 원천의 문서는 파일 저장소에 보관한 원본을 낸다(임시 삭제한 문서도 보관 기간 동안은
낸다. ADR 0013). 가져오는 원천의 문서는 그 원천의 커넥터로 파일 하나를 읽어, 읽은 내용의 해시가
문서의 내용 해시와 같을 때만 낸다. 조각은 색인할 때의 내용에서 나왔으므로 그 뒤에 바뀐 파일을
보이면 조각을 골라 넘어간 쪽이 그 조각의 자리가 아니게 된다.

거절은 다섯이다. 없는 문서와 영구 삭제한 문서는 404 `document_not_found`, 지운 원천의 문서는 409
`source_deleted`, 임시 삭제한 가져온 문서는 409 `original_unavailable`, 파일이 바뀌었거나 없거나
커넥터가 거절한 것(링크나 보통 파일이 아닌 것으로 바뀐 때)은 409 `original_changed`, 원천을 읽지
못했거나 `READ_TIMEOUT_SECONDS`까지 돌아오지 않았거나 같은 설정의 읽기가 남아 막힌 것은 503
`source_unreadable`이다. 돌아오지 않은 읽기는 커넥터 호출 장치가 ADR 0023의 기억에 그 원천의
커넥터 이름과 설정으로 넣어, 남아 있는 동안은 같은 원천의 원본 요청이 기다리지 않고 503이다.

원본의 내용과 키는 예외의 글에도 로그에도 싣지 않는다(원칙 V).
"""

import asyncio
import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from rag_engine.domain.connectors import (
    ConnectorBrokenError,
    ConnectorCallBlockedError,
    ConnectorCallTimedOutError,
    ConnectorError,
    ConnectorFailureReason,
    ConnectorUnavailableError,
)
from rag_engine.domain.entities import Document, JsonValue, Source, SourceKind
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import BlobStore, ConnectorRegistry, UnitOfWork

# 가져오는 원천의 원본 읽기가 기다리는 한도(초). 중계의 30초 한도 안에서 재지 않고 정한 값이다
# (명세 "원본 내기"). 시험은 이 값을 짧게 바꾼다. 부를 때마다 읽는다.
READ_TIMEOUT_SECONDS: Final = 20.0

_CHANGED_REASONS: Final = frozenset(
    {
        ConnectorFailureReason.NOT_FOUND,
        ConnectorFailureReason.REJECTED,
        ConnectorFailureReason.TOO_LARGE,
    }
)


@dataclass(frozen=True, slots=True)
class Original:
    """낼 원본. `key`는 문서의 키 전체이고 파일 이름은 부르는 쪽이 마지막 토막에서 만든다.
    `mime`은 문서의 형식이다(`Content-Type`을 고르는 것은 부르는 쪽이다)."""

    data: bytes
    key: str
    mime: str


async def get_original(
    unit_of_work: UnitOfWork,
    blob_store: BlobStore,
    connectors: ConnectorRegistry,
    document_id: UUID,
    *,
    max_bytes: int,
) -> Original:
    async with unit_of_work.begin() as transaction:
        document = await transaction.documents.get(document_id)
        if document is None or document.purged_at is not None:
            raise RequestError(ErrorCode.DOCUMENT_NOT_FOUND, "문서를 찾을 수 없다")
        source = await transaction.catalog.get_source_by_id(document.source_id)
    if source is None:
        raise RequestError(ErrorCode.DOCUMENT_NOT_FOUND, "문서를 찾을 수 없다")
    if source.deleted_at is not None:
        raise RequestError(ErrorCode.SOURCE_DELETED, "지운 원천의 문서다")
    if source.kind is SourceKind.PUSH:
        data = await _stored(blob_store, document)
    else:
        data = await _read_from_source(connectors, source, document, max_bytes=max_bytes)
    return Original(data, document.key, document.mime)


async def _stored(blob_store: BlobStore, document: Document) -> bytes:
    if document.blob_path is None:
        raise RequestError(ErrorCode.ORIGINAL_UNAVAILABLE, "보관한 원본이 없다")
    return await blob_store.read(document.blob_path)


async def _read_from_source(
    connectors: ConnectorRegistry, source: Source, document: Document, *, max_bytes: int
) -> bytes:
    if document.deleted_at is not None:
        raise RequestError(
            ErrorCode.ORIGINAL_UNAVAILABLE, "임시 삭제한 가져온 문서의 원본은 낼 수 없다"
        )
    if source.connector is None or source.config is None:
        raise RequestError(ErrorCode.SOURCE_UNREADABLE, "원천을 읽을 수 없다")
    data = await _fetch(connectors, source.connector, source.config, source.name, document.key)
    if len(data) > max_bytes:
        # 동기화 뒤에 운영자가 상한을 낮췄을 수 있다. 색인이 받은 파일이 아니라고 본다.
        raise RequestError(ErrorCode.ORIGINAL_CHANGED, "원천의 파일이 바뀌었다")
    digest = await asyncio.to_thread(lambda: hashlib.sha256(data).hexdigest())
    if digest != document.content_hash:
        raise RequestError(ErrorCode.ORIGINAL_CHANGED, "원천의 파일이 바뀌었다")
    return data


async def _fetch(
    connectors: ConnectorRegistry,
    connector: str,
    config: Mapping[str, JsonValue],
    source_name: str,
    key: str,
) -> bytes:
    """커넥터로 파일 하나를 읽는다. 예외의 글에 키나 경로가 실리지 않게 `except` 밖에서 올린다."""
    changed = False
    try:
        reader = connectors.open_reader(
            connector, config, source=source_name, timeout_seconds=READ_TIMEOUT_SECONDS
        )
        fetched = await reader.fetch(key)
    except ConnectorError as error:
        changed = error.reason in _CHANGED_REASONS
    except (
        ConnectorUnavailableError,
        ConnectorCallTimedOutError,
        ConnectorCallBlockedError,
        ConnectorBrokenError,
    ):
        pass
    else:
        return fetched.data
    if changed:
        raise RequestError(ErrorCode.ORIGINAL_CHANGED, "원천의 파일이 바뀌었거나 사라졌다")
    raise RequestError(ErrorCode.SOURCE_UNREADABLE, "원천을 읽을 수 없다")
