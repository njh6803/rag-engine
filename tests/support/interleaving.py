"""수집과 작업이 엇갈리는 순간을 정하는 시험 도우미(명세 Testing Decisions의 동시성 교차).

실제 테스트 PostgreSQL 위에서 교차 시점을 정한다. 끼어들 일은 대개 한 번만 하고(`FailingRunner`는
파싱을 부를 때마다 돈다), 나머지는 실제 포트에 맡긴다. 임베딩 직전과 파싱 직전에 끼어드는 것은 작업
쪽, 원본을 쓴 직후와 지우기 직전에 끼어드는 것은 수집 쪽이다.
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable, Collection, Sequence
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path
from uuid import UUID

from rag_engine.adapters.blob_store import LocalBlobStore
from rag_engine.domain.entities import IndexVersion
from rag_engine.domain.errors import ErrorCode, PermanentFailure, TransientFailure
from rag_engine.domain.parsing import ParsedDocument, ParserVersion
from rag_engine.domain.ports import Embedder, EmbedderFor, Transaction, UnitOfWork

type Interloper = Callable[[], Awaitable[None]]


class InterruptingEmbedder:
    """임베딩 직전에 끼어들 일을 한 번 한다. 나머지는 실제 임베더에 맡긴다."""

    def __init__(self, inner: Embedder, interrupt: Interloper) -> None:
        self._inner = inner
        self._interrupt = interrupt
        self._interrupted = False

    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        if not self._interrupted:
            self._interrupted = True
            await self._interrupt()
        return await self._inner.embed(texts)

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        return await self._inner.count_tokens(texts)

    async def special_token_count(self) -> int:
        return await self._inner.special_token_count()

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        return await self._inner.token_spans(text)


def interrupting_embedder_for(embedder_for: EmbedderFor, interrupt: Interloper) -> EmbedderFor:
    """임베딩 직전에 한 번 끼어드는 임베더를 버전마다 낸다."""

    def make(version: IndexVersion) -> Embedder:
        return InterruptingEmbedder(embedder_for(version), interrupt)

    return make


class FlakyUnitOfWork:
    """앞의 `failures`번의 `begin()`을 일시 실패로 터뜨리고 그 뒤는 실제 작업 단위에 맡긴다. 첫째
    단계 전에 데이터베이스가 끊긴 시도를 흉내 낸다."""

    def __init__(self, inner: UnitOfWork, failures: int = 1) -> None:
        self._inner = inner
        self._remaining = failures
        self._error: Exception | None = None

    def fail_next(self, count: int = 1, *, error: Exception | None = None) -> None:
        """앞으로의 `begin()` `count`번을 터뜨린다. `error`가 없으면 일시 실패이고, 있으면 그 예외다
        (일시 실패 갈래에 들지 않는 예기치 않은 예외를 흉내 낸다). 처리 도중에 끼어들어 다음 작업
        단위만 실패시킬 때 쓴다."""
        self._remaining = count
        self._error = error

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        if self._remaining > 0:
            self._remaining -= 1
            raise self._error or TransientFailure(
                ErrorCode.DATABASE_UNAVAILABLE, "시험용 일시 실패"
            )
        return self._inner.begin()


class WatchedUnitOfWork:
    """실제 작업 단위에 맡기되, 작업 단위 하나가 끝난 것을 시험이 볼 수 있게 `ended`를 세운다.
    상시 작업자의 슬롯은 꺼내기의 작업 단위가 끝나면 멈추는 지점 없이 쉬는 자리로 들어가므로,
    일이 없는 작업자가 첫 꺼내기를 마친 순간은 슬롯이 쉬고 있는 순간이다."""

    def __init__(self, inner: UnitOfWork) -> None:
        self._inner = inner
        self.ended = asyncio.Event()

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        async with self._inner.begin() as transaction:
            yield transaction
        self.ended.set()


class PausingUnitOfWork:
    """`pause_on`번째 `begin()`의 작업 단위를 본문을 마친 뒤 커밋하기 직전에 멈춘다. 그 작업 단위는
    쓰기를 마치고 잠금을 쥔 채 `release`가 서기를 기다리므로, 연결 둘로 "한쪽 작업 단위를 열어 둔
    채 다른 쪽을 돌리는" 시험을 쓸 수 있다. 멈춘 순간 `paused`가 선다."""

    def __init__(self, inner: UnitOfWork, pause_on: int) -> None:
        self._inner = inner
        self._pause_on = pause_on
        self._begun = 0
        self.paused = asyncio.Event()
        self.release = asyncio.Event()

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        self._begun += 1
        mine = self._begun
        async with self._inner.begin() as transaction:
            yield transaction
            if mine == self._pause_on:
                self.paused.set()
                await self.release.wait()


class FailingCommitUnitOfWork:
    """`fail_on`번째 `begin()`의 작업 단위를 본문을 마친 뒤 커밋하지 않고 일시 실패로 끝낸다. 교착
    (`40P01`)에서 어댑터가 내는 것과 같은 예외를, 그 작업 단위의 쓰기를 모두 마친 뒤에 던진다."""

    def __init__(self, inner: UnitOfWork, fail_on: int) -> None:
        self._inner = inner
        self._fail_on = fail_on
        self._begun = 0

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        self._begun += 1
        mine = self._begun
        async with self._inner.begin() as transaction:
            yield transaction
            if mine == self._fail_on:
                raise TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "시험용 일시 실패")


class RejectingEmbedder:
    """임베딩만 영구 실패로 거부하는 임베더. 토큰 세기는 실제 임베더에 맡긴다."""

    def __init__(self, inner: Embedder, code: ErrorCode) -> None:
        self._inner = inner
        self._code = code

    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        raise PermanentFailure(self._code, "시험용 영구 실패")

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        return await self._inner.count_tokens(texts)

    async def special_token_count(self) -> int:
        return await self._inner.special_token_count()

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        return await self._inner.token_spans(text)


def rejecting_embedder_for(
    embedder_for: EmbedderFor, rejected: Collection[UUID], code: ErrorCode
) -> EmbedderFor:
    """`rejected`에 든 버전의 임베딩만 영구 실패로 거부한다."""

    def make(version: IndexVersion) -> Embedder:
        inner = embedder_for(version)
        return RejectingEmbedder(inner, code) if version.id in rejected else inner

    return make


class FailingRunner:
    """파싱이 영구 실패하는 실행기. `before_failing`을 주면 실패하기 직전에 끼어들 일을 한다."""

    def __init__(
        self,
        code: ErrorCode = ErrorCode.PARSE_FAILED,
        before_failing: Interloper | None = None,
    ) -> None:
        self._code = code
        self._before_failing = before_failing

    def current_version(self, mime: str) -> ParserVersion | None:
        return None

    async def parse(self, data: bytes, mime: str) -> ParsedDocument:
        if self._before_failing is not None:
            await self._before_failing()
        raise PermanentFailure(self._code, "시험용 영구 실패")


class TransientFailingRunner:
    """파싱을 잠시 하다가 일시 실패하는 실행기. 파싱에 든 시간이 로그에 남는지 보려고 쓴다."""

    def current_version(self, mime: str) -> ParserVersion | None:
        return None

    async def parse(self, data: bytes, mime: str) -> ParsedDocument:
        await asyncio.sleep(0.01)
        raise TransientFailure(ErrorCode.DATABASE_UNAVAILABLE, "시험용 일시 실패")


class InterruptingBlobStore(LocalBlobStore):
    """원본을 쓴 직후(`after_write`)나 원본을 지우기 직전(`before_delete`)에 다른 수집이 끼어들게
    한다. 끼어들 일은 각각 한 번이다."""

    def __init__(
        self,
        root: Path,
        *,
        after_write: Interloper | None = None,
        before_delete: Interloper | None = None,
    ) -> None:
        super().__init__(root)
        self._after_write = after_write
        self._before_delete = before_delete

    async def write(self, key: str, data: bytes) -> None:
        await super().write(key, data)
        interloper, self._after_write = self._after_write, None
        if interloper is not None:
            await interloper()

    async def delete(self, key: str) -> None:
        interloper, self._before_delete = self._before_delete, None
        if interloper is not None:
            await interloper()
        await super().delete(key)
