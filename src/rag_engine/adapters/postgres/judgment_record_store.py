"""`JudgmentRecordStore` 어댑터. 판정의 기록(`eval_judgments`)이다(eval-screen 명세 "LLM 관련성
판정", 티켓 23).

질의와 조각의 글은 sha256 지문으로만 가리키고 글은 담지 않는다. 여러 판정이 같은 행을 쓰므로, 한
작업 단위 안에서는 열쇠(질의 지문, 글 지문)의 순서로 쓰고 지워 서로 기다리다 멈추지 않게 한다.
psycopg는 한 문장에 바인드 파라미터를 65535개까지만 받으므로 쌍을 묶음으로 나눠 보낸다.
"""

from collections.abc import Collection, Mapping
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.evaluation_judgments import JudgeIdentity
from rag_engine.domain.identifiers import new_id

_RECORDS: Final = tables.eval_judgments.c
_BATCH: Final = 1_000
_KEY: Final = (
    _RECORDS.model,
    _RECORDS.prompt_version,
    _RECORDS.query_sha256,
    _RECORDS.text_sha256,
)


class PostgresJudgmentRecordStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def find(
        self, identity: JudgeIdentity, keys: Collection[tuple[str, str]]
    ) -> dict[tuple[str, str], bool]:
        pair = sa.tuple_(_RECORDS.query_sha256, _RECORDS.text_sha256)
        wanted = list(keys)
        found: dict[tuple[str, str], bool] = {}
        for start in range(0, len(wanted), _BATCH):
            rows = await self._connection.execute(
                sa.select(_RECORDS.query_sha256, _RECORDS.text_sha256, _RECORDS.relevant).where(
                    _RECORDS.model == identity.model,
                    _RECORDS.prompt_version == identity.prompt_version,
                    pair.in_(wanted[start : start + _BATCH]),
                )
            )
            found.update({(row[0], row[1]): row[2] for row in rows})
        return found

    async def save(
        self, identity: JudgeIdentity, verdicts: Mapping[tuple[str, str], bool], used_at: datetime
    ) -> None:
        ordered = sorted(verdicts)
        for start in range(0, len(ordered), _BATCH):
            statement = insert(tables.eval_judgments).values(
                [
                    {
                        "id": new_id(),
                        "model": identity.model,
                        "prompt_version": identity.prompt_version,
                        "query_sha256": query_sha256,
                        "text_sha256": text_sha256,
                        "relevant": verdicts[query_sha256, text_sha256],
                        "last_used_at": used_at,
                    }
                    for query_sha256, text_sha256 in ordered[start : start + _BATCH]
                ]
            )
            await self._connection.execute(
                statement.on_conflict_do_update(
                    index_elements=list(_KEY),
                    set_={
                        "relevant": statement.excluded.relevant,
                        "last_used_at": statement.excluded.last_used_at,
                    },
                )
            )

    async def delete_unused(self, used_before: datetime, limit: int) -> int:
        unused = _RECORDS.last_used_at <= used_before
        ids: list[UUID] = list(
            await self._connection.scalars(
                sa.select(_RECORDS.id).where(unused).order_by(*_KEY).limit(limit).with_for_update()
            )
        )
        if not ids:
            return 0
        deleted = await self._connection.scalars(
            sa.delete(tables.eval_judgments)
            .where(_RECORDS.id.in_(ids), unused)
            .returning(_RECORDS.id)
        )
        return len(deleted.all())
