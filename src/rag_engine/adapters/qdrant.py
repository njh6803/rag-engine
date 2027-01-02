"""검색 사본 어댑터(`SearchCopy`). Qdrant의 REST API를 부른다(ADR 0046, qdrant-search 명세 "검색
사본의 모양과 이름", "따르는 것과 범위").

색인 버전마다 컬렉션 하나다. 이름은 `rag_`, 데이터베이스 이름의 sha256 앞 여덟 글자, `_`, 사본
UUID의 32자리를 이은 것이다. 점의 식별자는 조각 UUID이고 벡터 칸 `dense`(코사인), 낱말 칸
`words`(낱말 번호와 값. 드문 낱말의 무게는 Qdrant가 셈한다), 딸린 값 `document`, `group`,
`updated_at`과 그 셋의 찾기 색인을 둔다. 낱말의 번호는 crc32이고 값은 BM25(k1=1.2, b=0.75, 조각의
평균 길이 176)다. 여기의 이름과 셈은 `SEARCH_COPY_FORMAT_VERSION`에 든다.

**실패는 까닭과 HTTP 상태 번호만 싣는다.** Qdrant의 오류 글에는 요청에 실은 값이 되돌아올 수 있어
읽어 가르기만 하고 옮기지 않는다. httpx와 pydantic의 예외도 잇지 않는다(원인 사슬에 주소와 본문이
실린다). 요청마다 남는 httpx의 로그 줄은 버린다. 답을 받지 못한 실패는 예외의 종류 이름만 로그
한 줄에 남기고, 같은 종류가 이어지면 되풀이하지 않는다.

**프록시와 다른 주소.** 환경 변수의 프록시를 따르지 않는다. 따르면 비밀 키와 질의의 벡터가 프록시로
나간다. 인증서는 `SSL_CERT_FILE`, `SSL_CERT_DIR`을 읽는다. 다른 주소로 가라는 답(3xx)도 따르지
않는다. 따르면 `api-key` 머리가 그 주소로 간다.
"""

import asyncio
import hashlib
import json
import logging
import re
import zlib
from collections.abc import AsyncIterator, Collection, Mapping, Sequence
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError

from rag_engine.adapters.log_format import log_event
from rag_engine.adapters.request_log import without_request_log
from rag_engine.adapters.service_reach import SocketServiceReach
from rag_engine.domain.diag_checks import reportable_host
from rag_engine.domain.entities import CandidateScan, JsonValue, SearchFilter
from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from rag_engine.domain.search_copy import (
    CopyCandidates,
    CopyChunk,
    CopyChunkValues,
    CopyHit,
    CopyQuery,
    CopyStoreProbe,
)
from rag_engine.domain.service_reach import UnreachableReason

_LOGGER: Final = logging.getLogger(__name__)

_DENSE: Final = "dense"
_WORDS: Final = "words"
_INDEXED_FIELDS: Final = (
    ("document", "keyword"),
    ("group", "keyword"),
    ("updated_at", "datetime"),
)

_K1: Final = 1.2
_B: Final = 0.75
# 평가 세트의 조각 2,193개에서 진짜 평균이 175.6낱말이었다. 절반이나 두 배로 적어도 결과가 거의 같아
# 설치마다 셈하지 않는다(명세 "검색 사본의 모양과 이름").
_AVERAGE_LENGTH: Final = 176

# 기다리는 시간(초. 명세 "설정"). 넣기와 지우기의 값을 컬렉션을 만들고 읽는 요청도 쓴다. 검색은 검색
# 전체의 시간 제한에서 남은 만큼을 받는다.
_CONNECT_SECONDS: Final = 2.0
_WRITE_SECONDS: Final = 60.0
_DELETE_COLLECTION_SECONDS: Final = 5.0
_PROBE_SECONDS: Final = 1.0

# Qdrant 1.20.0은 쉬는 HTTP 연결을 설정값 5초(`http_keep_alive_timeout_sec`의 기본값이고 설치
# 구성은 바꾸지 않는다) 뒤에 닫는다. 잰 값은 4.50~5.00초다
# (`.scratch/qdrant-search/probes/idle-connection-reuse/server_idle_close_out.txt`). httpx의 기본
# 간직 시간도 5초라, 앞 요청 뒤 5초 안팎에 온 요청이 닫히는 중인 연결을 타고 나가 실패했다. 서버나
# 중계가 쉬는 연결을 닫는 시간보다 충분히 짧게 간직해야 그 연결을 다시 쓰지 않는다.
_KEEPALIVE_SECONDS: Final = 2.0
# `httpx.Limits`를 직접 만들면 적지 않은 상한이 무제한이 된다. httpx 클라이언트의 기본값을 적는다.
_MAX_CONNECTIONS: Final = 100
_MAX_IDLE_CONNECTIONS: Final = 20

# 반영을 마친 뒤에 답하라고 Qdrant에 알린다.
_WAIT: Final = {"wait": "true"}
_SCROLL_PAGE_SIZE: Final = 1000
_NO_SPACE_TEXT: Final = b"No space left on device"
_ALREADY_EXISTS: Final = 409
# 진단 묶음에 싣는 Qdrant의 버전 글. 버전이 아닌 글은 싣지 않는다(원칙 V).
_VERSION_PATTERN: Final = re.compile(r"\d{1,4}(\.\d{1,4}){1,3}(-[0-9A-Za-z.]{1,20})?")


class _Update(BaseModel):
    status: str


class _UpdateAnswer(BaseModel):
    result: _Update


class _RootAnswer(BaseModel):
    version: str


class _CollectionName(BaseModel):
    name: str


class _Collections(BaseModel):
    collections: list[_CollectionName]


class _CollectionsAnswer(BaseModel):
    result: _Collections


class _Scored(BaseModel):
    id: UUID
    score: float


class _Found(BaseModel):
    points: list[_Scored]


class _SearchAnswer(BaseModel):
    result: list[_Found]


class _Payload(BaseModel):
    document: UUID
    group: UUID
    updated_at: datetime


class _Stored(BaseModel):
    id: UUID
    payload: _Payload


class _Page(BaseModel):
    points: list[_Stored]
    next_page_offset: UUID | None


class _ScrollAnswer(BaseModel):
    result: _Page


def collection_prefix(database_name: str) -> str:
    """데이터베이스 하나의 컬렉션 이름 앞머리."""
    digest = hashlib.sha256(database_name.encode()).hexdigest()
    return f"rag_{digest[:8]}_"


class QdrantSearchCopy:
    """`database_name`은 컬렉션 이름의 앞머리를 정한다. 이름이 다른 데이터베이스는 서로의 컬렉션을
    보지도 지우지도 않는다."""

    def __init__(
        self,
        url: str,
        api_key: str,
        database_name: str,
        *,
        scroll_page_size: int = _SCROLL_PAGE_SIZE,
    ) -> None:
        self._url = url
        self._client = httpx.AsyncClient(
            base_url=url,
            # 답을 압축하지 말라고 적는다. 적지 않으면 httpx가 gzip을 받겠다고 적어 보낸다. 그러면
            # Qdrant는 1,024바이트 이상인 본문을 압축해 답의 머리와 따로 보내고, 압축한 본문이 패킷
            # 하나보다 작으면 머리를 받았다는 확인이 온 뒤에야 나간다. 쉬지 않고 이어서 물으면 그
            # 확인이 40밀리초 넘게 늦는다. 사본을 통째로 읽는 큰 답도 압축하지 않는 편이 빨랐다.
            # 까닭을 본 방법은 `.scratch/qdrant-search/probes/README.md`의 "손으로 본 것"에, 잰 값은
            # 그 옆의 `compressed-answers/compressed_answers_out.txt`에 있다.
            headers={"api-key": api_key, "accept-encoding": "identity"},
            trust_env=False,
            # `trust_env=False`는 `SSL_CERT_FILE`과 `SSL_CERT_DIR`도 끈다. 컨텍스트를 따로 지어
            # 읽는다.
            verify=httpx.create_ssl_context(),
            follow_redirects=False,
            limits=httpx.Limits(
                max_connections=_MAX_CONNECTIONS,
                max_keepalive_connections=_MAX_IDLE_CONNECTIONS,
                keepalive_expiry=_KEEPALIVE_SECONDS,
            ),
        )
        self._logged_failure: str | None = None
        self._prefix = collection_prefix(database_name)
        self._scroll_page_size = scroll_page_size

    @property
    def collection_prefix(self) -> str:
        """이 설치의 컬렉션 이름 앞머리."""
        return self._prefix

    async def aclose(self) -> None:
        await self._client.aclose()

    async def create_collection(self, copy_id: UUID, dimensions: int) -> None:
        body: dict[str, JsonValue] = {
            "vectors": {_DENSE: {"size": dimensions, "distance": "Cosine"}},
            "sparse_vectors": {_WORDS: {"modifier": "idf"}},
        }
        response = await self._send(
            "PUT", self._path(copy_id), body=body, limit_seconds=_WRITE_SECONDS
        )
        # 앞선 시도가 컬렉션만 만들고 끊겼을 수 있다. 그대로 두고 찾기 색인을 마저 만든다.
        if response.status_code != _ALREADY_EXISTS:
            _ensure_success(response)
        for field, kind in _INDEXED_FIELDS:
            await self._change(
                "PUT",
                self._path(copy_id, "/index"),
                {"field_name": field, "field_schema": kind},
            )

    async def delete_collection(self, copy_id: UUID) -> None:
        # 없는 컬렉션을 지우라고 해도 200이다.
        response = await self._send(
            "DELETE", self._path(copy_id), limit_seconds=_DELETE_COLLECTION_SECONDS
        )
        _ensure_success(response)

    async def list_collections(self) -> frozenset[UUID]:
        return await self._own_collections(_WRITE_SECONDS)

    async def upsert_chunks(self, copy_id: UUID, chunks: Sequence[CopyChunk]) -> None:
        if not chunks:
            return
        points: list[JsonValue] = [_point(chunk) for chunk in chunks]
        await self._change("PUT", self._path(copy_id, "/points"), {"points": points})

    async def delete_other_chunks(
        self, copy_id: UUID, document_id: UUID, keep: Collection[UUID]
    ) -> None:
        condition: dict[str, JsonValue] = {
            "must": [{"key": "document", "match": {"value": str(document_id)}}]
        }
        if keep:
            condition["must_not"] = [{"has_id": sorted(str(chunk_id) for chunk_id in keep)}]
        await self._change("POST", self._path(copy_id, "/points/delete"), {"filter": condition})

    async def search_candidates(
        self, copy_id: UUID, query: CopyQuery, *, limit_seconds: float
    ) -> CopyCandidates:
        # 빈 목록을 조건으로 보내면 거르지 않는다는 뜻으로 읽힐 수 있어 묻지 않는다.
        if query.filter.group_ids == ():
            return CopyCandidates((), ())
        searches = _searches(query)
        body: dict[str, JsonValue] = {"searches": searches}
        response = await self._send(
            "POST",
            self._path(copy_id, "/points/query/batch"),
            body=body,
            limit_seconds=limit_seconds,
        )
        _ensure_success(response)
        answer = _read(response, _SearchAnswer)
        if len(answer.result) != len(searches):
            raise SearchCopyError(CopyFailureReason.REJECTED, response.status_code)
        found = [
            tuple(CopyHit(point.id, point.score) for point in result.points)
            for result in answer.result
        ]
        return CopyCandidates(found[0], found[1] if len(found) > 1 else ())

    async def chunk_values(self, copy_id: UUID) -> AsyncIterator[CopyChunkValues]:
        offset: UUID | None = None
        while True:
            body: dict[str, JsonValue] = {
                "limit": self._scroll_page_size,
                "with_payload": True,
                "with_vector": False,
            }
            if offset is not None:
                body["offset"] = str(offset)
            response = await self._send(
                "POST",
                self._path(copy_id, "/points/scroll"),
                body=body,
                limit_seconds=_WRITE_SECONDS,
            )
            _ensure_success(response)
            page = _read(response, _ScrollAnswer).result
            for point in page.points:
                payload = point.payload
                yield CopyChunkValues(point.id, payload.document, payload.group, payload.updated_at)
            offset = page.next_page_offset
            if offset is None:
                return

    async def check_access(self) -> None:
        # 컬렉션의 목록을 묻는다. 키가 틀리면 401이 온다.
        await self._own_collections(_PROBE_SECONDS)

    async def probe(self, *, limit_seconds: float) -> CopyStoreProbe:
        """임베딩 서버의 점검과 같은 세 단계(이름 풀기, 연결, 응답)로 닿는지 본 뒤, 버전(`/`)과
        컬렉션의 목록(키)을 함께 묻는다. 셋의 결과를 `limit_seconds` 안에 낸다.

        닿는 것을 `/healthz`로 먼저 보는 까닭은 그 길(`reach_http`)이 이름 풀기를 데몬 스레드에서
        해, 이름 풀기가 아예 멈춘 설치에서도 명령이 끝나기 때문이다. 뒤의 두 요청은 `httpx`가
        이름을 다시 푼다. 첫 조회에만 답하고 멈추는 DNS에서는 결과를 낸 뒤 프로세스가 끝나는 데
        더 걸릴 수 있다."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + limit_seconds
        try:
            with without_request_log():
                reached = await SocketServiceReach().reach_http(
                    str(self._client.base_url.join("healthz")), limit=limit_seconds
                )
        except ValueError:  # 국제화 도메인으로 읽지 못하는 호스트(`idna`의 오류)
            return CopyStoreProbe(
                "", 0, CopyFailureReason.UNREACHABLE, UnreachableReason.OTHER, None
            )
        host = reportable_host(reached.host, url=self._url)
        port = reached.port if host else 0
        # 200이 아닌 답은 닿은 것이다. 키를 묻는 답이 까닭을 가른다.
        if reached.reason not in (None, UnreachableReason.BAD_STATUS):
            return CopyStoreProbe(host, port, CopyFailureReason.UNREACHABLE, reached.reason, None)
        remaining = max(deadline - loop.time(), 0.0)
        version, (failure, timed_out) = await asyncio.gather(
            self._version(remaining), self._access_failure(remaining)
        )
        if failure is not CopyFailureReason.UNREACHABLE:
            return CopyStoreProbe(host, port, failure, None, version)
        reason = UnreachableReason.TIMEOUT if timed_out else UnreachableReason.OTHER
        return CopyStoreProbe(host, port, failure, reason, None)

    async def _version(self, limit_seconds: float) -> str | None:
        try:
            response = await self._send("GET", "/", limit_seconds=limit_seconds)
            _ensure_success(response)
            version = _read(response, _RootAnswer).version
        except SearchCopyError:
            return None
        return version if _VERSION_PATTERN.fullmatch(version) else None

    async def _access_failure(self, limit_seconds: float) -> tuple[CopyFailureReason | None, bool]:
        """컬렉션의 목록을 물어 실패의 까닭과, 시간 안에 답이 없었는지를 낸다."""
        try:
            await self._own_collections(limit_seconds)
        except SearchCopyError as error:
            return error.reason, error.timed_out
        return None, False

    def _path(self, copy_id: UUID, suffix: str = "") -> str:
        return f"/collections/{self._prefix}{copy_id.hex}{suffix}"

    async def _own_collections(self, limit_seconds: float) -> frozenset[UUID]:
        response = await self._send("GET", "/collections", limit_seconds=limit_seconds)
        _ensure_success(response)
        names = (found.name for found in _read(response, _CollectionsAnswer).result.collections)
        return frozenset(
            copy_id
            for name in names
            if name.startswith(self._prefix)
            and (copy_id := _copy_id(name.removeprefix(self._prefix))) is not None
        )

    async def _change(self, method: str, path: str, body: Mapping[str, JsonValue]) -> None:
        """넣기, 지우기, 찾기 색인 만들기. Qdrant가 반영을 마쳤다고 답할 때까지 기다린다. 받아
        두기만 했다는 답은 닿지 못한 것과 같이 다룬다. 표시를 지운 뒤에 반영이 실패해도 알 수 없기
        때문이다."""
        response = await self._send(
            method, path, body=body, params=_WAIT, limit_seconds=_WRITE_SECONDS
        )
        _ensure_success(response)
        if _read(response, _UpdateAnswer).result.status != "completed":
            raise SearchCopyError(CopyFailureReason.UNREACHABLE, response.status_code)

    async def _send(
        self,
        method: str,
        path: str,
        *,
        limit_seconds: float,
        body: Mapping[str, JsonValue] | None = None,
        params: Mapping[str, str] | None = None,
    ) -> httpx.Response:
        content = None if body is None else _encode(body)
        response: httpx.Response | None = None
        reason = CopyFailureReason.UNREACHABLE
        timed_out = False
        error_type = ""
        with without_request_log():
            try:
                # httpx의 시간 제한은 읽기 한 번처럼 단계마다 걸린다. 답이 조금씩 오면 끝나지
                # 않으므로 요청 전체에도 건다.
                async with asyncio.timeout(limit_seconds):
                    response = await self._client.request(
                        method,
                        path,
                        content=content,
                        headers=None if content is None else {"content-type": "application/json"},
                        params=params,
                        timeout=httpx.Timeout(
                            limit_seconds, connect=min(_CONNECT_SECONDS, limit_seconds)
                        ),
                    )
            except (TimeoutError, httpx.TimeoutException) as error:
                timed_out = True
                error_type = type(error).__name__
            except httpx.TransportError as error:
                error_type = type(error).__name__
            except httpx.HTTPError as error:
                reason = CopyFailureReason.REJECTED
                error_type = type(error).__name__
        # `except` 밖에서 올려 httpx의 예외가 원인 사슬에 남지 않게 한다.
        if response is None:
            self._log_failure(error_type)
            raise SearchCopyError(reason, timed_out=timed_out)
        self._logged_failure = None
        return response

    def _log_failure(self, error_type: str) -> None:
        """답을 받지 못한 실패를 예외의 종류 이름으로만 남긴다. 글에는 주소와 값이 실릴 수 있어
        싣지 않는다(원칙 V). 같은 종류가 이어지면 한 번만 남기고 답을 받으면 다시 남긴다.
        작업자가 Qdrant에 닿을 때까지 5초마다 다시 물어, 멈춘 동안 같은 줄이 쌓이기 때문이다."""
        if error_type == self._logged_failure:
            return
        self._logged_failure = error_type
        log_event(
            _LOGGER, "search_copy_request_failed", level=logging.WARNING, error_type=error_type
        )


def _ensure_success(response: httpx.Response) -> None:
    if not response.is_success:
        raise SearchCopyError(_reason(response), response.status_code)


def _reason(response: httpx.Response) -> CopyFailureReason:
    match response.status_code:
        case 401 | 403:
            return CopyFailureReason.BAD_KEY
        case 500 if _NO_SPACE_TEXT in response.content:
            return CopyFailureReason.NO_SPACE
        case 404:
            return CopyFailureReason.MISSING
        case 400 | 413 | 422:
            return CopyFailureReason.INVALID
        case _:
            return CopyFailureReason.REJECTED


def _read[Answer: BaseModel](response: httpx.Response, model: type[Answer]) -> Answer:
    answer: Answer | None = None
    try:
        answer = model.model_validate_json(response.content)
    except ValidationError:
        pass
    if answer is None:
        raise SearchCopyError(CopyFailureReason.REJECTED, response.status_code)
    return answer


def _encode(body: Mapping[str, JsonValue]) -> bytes:
    """요청 본문의 글자. 저장해 둔 요청과 견주는 시험이 있으므로 여기서 정한다. 수가 아닌
    값(`nan`)은 보내기 전에 값이 잘못됨으로 올린다."""
    encoded: bytes | None = None
    try:
        encoded = json.dumps(
            body, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode()
    except ValueError:
        pass
    if encoded is None:
        raise SearchCopyError(CopyFailureReason.INVALID)
    return encoded


def _copy_id(text: str) -> UUID | None:
    try:
        copy_id = UUID(hex=text)
    except ValueError:
        return None
    return copy_id if copy_id.hex == text else None


def _word_number(word: str) -> int:
    return zlib.crc32(word.encode())


def _word_values(words: Mapping[str, int]) -> dict[str, JsonValue]:
    """조각의 낱말마다의 번호와 BM25 값. 서로 다른 낱말의 번호가 같으면 값을 더한다."""
    norm = _K1 * (1 - _B + _B * sum(words.values()) / _AVERAGE_LENGTH)
    values: dict[int, float] = {}
    for word, count in words.items():
        number = _word_number(word)
        values[number] = values.get(number, 0.0) + count * (_K1 + 1) / (count + norm)
    numbers = sorted(values)
    return {"indices": numbers, "values": [values[number] for number in numbers]}


def _point(chunk: CopyChunk) -> dict[str, JsonValue]:
    return {
        "id": str(chunk.chunk_id),
        "vector": {_DENSE: list(chunk.vector), _WORDS: _word_values(chunk.words)},
        "payload": {
            "document": str(chunk.document_id),
            "group": str(chunk.group_id),
            "updated_at": chunk.updated_at.astimezone(UTC).isoformat(),
        },
    }


def _conditions(search_filter: SearchFilter) -> list[JsonValue]:
    conditions: list[JsonValue] = []
    if search_filter.group_ids is not None:
        groups = [str(group_id) for group_id in search_filter.group_ids]
        conditions.append({"key": "group", "match": {"any": groups}})
    updated: dict[str, JsonValue] = {}
    if search_filter.updated_after is not None:
        updated["gte"] = search_filter.updated_after.astimezone(UTC).isoformat()
    if search_filter.updated_before is not None:
        updated["lt"] = search_filter.updated_before.astimezone(UTC).isoformat()
    if updated:
        conditions.append({"key": "updated_at", "range": updated})
    return conditions


def _searches(query: CopyQuery) -> list[JsonValue]:
    """벡터 검색 하나와, 낱말이 있으면 낱말 검색 하나. 질의의 낱말은 저마다 값 1이고 되풀이는 한
    번으로 친다. 거르는 조건이 있는 색인 벡터 검색에는 ACORN(조건에 맞는 조각이 드물 때 이웃의
    이웃까지 따라가며 찾는 방법)을 켠다. `max_selectivity`는 조건에 맞는 조각이 이 비율보다 많으면
    쓰지 않는다는 값이라 1.0은 한도를 없앤 것이다. 정확 탐색은 조각을 모두 세므로 켜지 않는다."""
    conditions = _conditions(query.filter)
    exact = query.scan is CandidateScan.EXACT
    params: dict[str, JsonValue] = {"exact": exact}
    if conditions and not exact:
        params["acorn"] = {"enable": True, "max_selectivity": 1.0}
    dense: dict[str, JsonValue] = {
        "query": list(query.vector),
        "using": _DENSE,
        "params": params,
        "limit": query.candidates,
    }
    searches: list[dict[str, JsonValue]] = [dense]
    numbers = sorted({_word_number(word) for word in query.words})
    if numbers:
        searches.append(
            {
                "query": {"indices": numbers, "values": [1.0] * len(numbers)},
                "using": _WORDS,
                "limit": query.candidates,
            }
        )
    if conditions:
        for search in searches:
            search["filter"] = {"must": conditions}
    return [*searches]
