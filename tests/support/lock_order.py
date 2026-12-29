"""잠금 차례의 판정 장치(qdrant-search 09, 명세 "반영 대기 표시"와 "서로를 기다리지 않음").

작업 단위는 잠글 지식베이스 행을 조각이나 버전 행을 고치기 전에 모두 잠그고, 그 뒤에는 새로
잠그지 않는다. 어기면 지식베이스 행을 잠근 뒤 버전 행을 고치는 작업 단위(버전 전환)와 서로를
기다릴 수 있다.
`watch_lock_order`가 `PostgresTransaction`마다 그 연결에서 도는 SQL 문장을 듣고 이 규칙을 본다.
메서드가 아니라 문장을 보므로 조각을 고치는 새 메서드도 따로 등록하지 않아도 걸린다.

위반은 그 자리에서 던지지 않고 적어 둔다. 작업자가 작업 안의 예외를 일시 실패로 삼킬 수 있어서다.
시험이 끝날 때 `require_lock_order`가 실패시킨다(`tests/conftest.py`).

못 보는 것: 따로 띄운 프로세스의 작업 단위, 작업 단위 밖의 연결, 외래 키 검사가 스스로 거는 행
잠금, 조인한 표로만 나오는 조각·버전 행의 잠금, 잠그는 읽기 없이 `knowledge_bases`를 고치거나 지우는
문장(시험의 준비 코드가 잠그지 않고 버전을 바꿔, 세면 그것까지 걸린다).
"""

import re
from collections.abc import Mapping, Sequence
from uuid import UUID

import pytest
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres.unit_of_work import PostgresTransaction

_LOCK_CLAUSE = r"\bFOR\s+(?:NO\s+KEY\s+UPDATE|UPDATE|KEY\s+SHARE|SHARE)\b"
# 조각이나 버전 행을 잡는 문장. 쓰기와 잠금 절이 있는 읽기다. `archived_chunks`는 낱말 경계에 걸려
# 들지 않는다.
_ROW_WRITE = re.compile(r"\b(?:INSERT INTO|UPDATE|DELETE FROM)\s+(?:chunks|index_versions)\b")
_ROW_LOCK = re.compile(rf"\bFROM\s+(?:chunks|index_versions)\b.*{_LOCK_CLAUSE}", re.DOTALL)
# 지식베이스 행을 잡는 문장. 잠그는 읽기와, 새 행을 만드는 쓰기다. 잡은 ID는 바인딩 값에 있다.
_KNOWLEDGE_BASE_LOCK = re.compile(rf"\bFROM\s+knowledge_bases\b.*{_LOCK_CLAUSE}", re.DOTALL)
_KNOWLEDGE_BASE_INSERT = re.compile(r"\bINSERT INTO\s+knowledge_bases\b")


class _HeldRows:
    """작업 단위 하나가 잡은 행."""

    def __init__(self, violations: list[str]) -> None:
        self._violations = violations
        self._knowledge_base_ids: set[UUID] = set()
        self._first_row_statement: str | None = None

    def see(
        self,
        connection: object,
        cursor: object,
        statement: str,
        parameters: Mapping[str, object] | Sequence[object],
        context: object,
        executemany: object,
    ) -> None:
        """`after_cursor_execute`의 듣는 자리."""
        if _KNOWLEDGE_BASE_INSERT.search(statement):
            self._knowledge_base_ids.update(_ids(parameters))
        elif _KNOWLEDGE_BASE_LOCK.search(statement):
            new = set(_ids(parameters)) - self._knowledge_base_ids
            if new and self._first_row_statement is not None:
                self._violations.append(
                    f"조각·버전 행을 잡은 뒤에 지식베이스 {sorted(map(str, new))} 행을 새로"
                    f" 잠갔다. 먼저 잡은 문장: {self._first_row_statement}"
                )
            self._knowledge_base_ids |= new
        elif _ROW_WRITE.search(statement) or _ROW_LOCK.search(statement):
            self._first_row_statement = self._first_row_statement or " ".join(statement.split())


def _ids(parameters: Mapping[str, object] | Sequence[object]) -> list[UUID]:
    if not isinstance(parameters, Mapping):
        return []
    return [value for value in parameters.values() if isinstance(value, UUID)]


def watch_lock_order(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """이 시험에서 만드는 `PostgresTransaction` 모두를 지켜보고, 위반이 쌓일 목록을 낸다."""
    violations: list[str] = []
    original = PostgresTransaction.__init__

    def watched(self: PostgresTransaction, connection: AsyncConnection) -> None:
        original(self, connection)
        assert connection.sync_connection is not None
        event.listen(connection.sync_connection, "after_cursor_execute", _HeldRows(violations).see)

    monkeypatch.setattr(PostgresTransaction, "__init__", watched)
    return violations


def require_lock_order(violations: Sequence[str]) -> None:
    assert not violations, "잠금 차례를 어겼다:\n" + "\n".join(violations)
