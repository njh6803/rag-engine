"""`RerankScoreStore` 어댑터. 리랭크 점수의 기록(`eval_rerank_scores`)이다(eval-screen 명세 "평가
실행", 티켓 11).

질의와 조각의 글은 sha256 지문으로만 가리키고 글은 담지 않는다. 여러 평가가 같은 행을 쓰므로, 한
작업 단위 안에서는 열쇠(모델, 질의 지문, 글 지문)의 순서로 쓰고 지워 서로 기다리다 멈추지 않게
한다.
"""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.identifiers import new_id

_SCORES: Final = tables.eval_rerank_scores.c
_KEY: Final = (_SCORES.model, _SCORES.query_sha256, _SCORES.text_sha256)


class PostgresRerankScoreStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def find(
        self, model: str, query_sha256: str, text_sha256s: Collection[str]
    ) -> dict[str, float]:
        rows = await self._connection.execute(
            sa.select(_SCORES.text_sha256, _SCORES.score).where(
                _SCORES.model == model,
                _SCORES.query_sha256 == query_sha256,
                _SCORES.text_sha256.in_(text_sha256s),
            )
        )
        return {row[0]: row[1] for row in rows}

    async def save(
        self, model: str, query_sha256: str, scores: Mapping[str, float], used_at: datetime
    ) -> None:
        if not scores:
            return
        statement = insert(tables.eval_rerank_scores).values(
            [
                {
                    "id": new_id(),
                    "model": model,
                    "query_sha256": query_sha256,
                    "text_sha256": text_sha256,
                    "score": scores[text_sha256],
                    "last_used_at": used_at,
                }
                for text_sha256 in sorted(scores)
            ]
        )
        await self._connection.execute(
            statement.on_conflict_do_update(
                index_elements=list(_KEY),
                set_={
                    "score": statement.excluded.score,
                    "last_used_at": statement.excluded.last_used_at,
                },
            )
        )

    async def delete_unused(self, used_before: datetime, limit: int) -> int:
        unused = _SCORES.last_used_at <= used_before
        ids: list[UUID] = list(
            await self._connection.scalars(
                sa.select(_SCORES.id).where(unused).order_by(*_KEY).limit(limit).with_for_update()
            )
        )
        if not ids:
            return 0
        deleted = await self._connection.scalars(
            sa.delete(tables.eval_rerank_scores)
            .where(_SCORES.id.in_(ids), unused)
            .returning(_SCORES.id)
        )
        return len(deleted.all())
