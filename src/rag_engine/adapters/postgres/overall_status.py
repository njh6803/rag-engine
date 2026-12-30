"""화면이 보이는 문서 상태(`OverallStatus`)를 고르는 SQL 조건.

문서 목록이 상태로 거르고 전체 수를 세려면 문서마다 상태를 데이터베이스가 가려야 한다. 같은 규칙을
파이썬으로 옮긴 것이 `rag_engine.app.admin_queries`의 문서 응답이고, 두 쪽이 같은 값을 내는지는
`tests/app/test_overall_status.py`의 한 표와, 반영 대기 표시의 규칙은
`tests/app/test_document_notice.py`의 표가 지킨다. 규칙의 원천은 core 명세 "화면이 쓰는 조회"와
qdrant-search 명세 "문서의 상태와 한 줄"이다.

볼 버전은 문서의 그룹이 든 지식베이스마다의 현재 버전이고, 현재 버전이 없는 지식베이스는 만드는 중인
버전이다. 지식베이스마다 만드는 중인 버전이 하나라는 것은 데이터베이스의 제약이 아니라 재색인
시작(`start_reindex`)의 검사가 지키는 전제다. 어기면 파이썬(처음 만난 버전만 본다)과 이 조건(모두
본다)이 갈릴 수 있다.
"""

from collections.abc import Collection

import sqlalchemy as sa

from rag_engine.adapters.postgres import tables
from rag_engine.domain.entities import (
    DocumentStatus,
    IndexStateStatus,
    IndexVersionStatus,
    JobStatus,
    OverallStatus,
)
from rag_engine.domain.errors import DOCUMENT_COPY_REASONS

_documents = tables.documents
_LIVE_STATUSES = frozenset(
    status for status in OverallStatus if status is not OverallStatus.DELETED
)


def of_deleted_source() -> sa.ColumnElement[bool]:
    """문서의 원천에 지움 표시가 서 있다. 문서 행이 아직 그대로여도 지워진 문서로 읽힌다."""
    return sa.exists().where(
        tables.sources.c.id == _documents.c.source_id, tables.sources.c.deleted_at.is_not(None)
    )


def _is_live() -> sa.ColumnElement[bool]:
    return sa.and_(_documents.c.deleted_at.is_(None), ~of_deleted_source())


def is_visible_version() -> sa.ColumnElement[bool]:
    """색인 버전 행이 볼 버전이다. 지식베이스의 현재 버전이고, 현재 버전이 없으면 만드는 중인
    버전이다."""
    versions = tables.index_versions
    current = versions.alias("current_version")
    has_no_current = ~sa.exists().where(
        current.c.knowledge_base_id == versions.c.knowledge_base_id,
        current.c.status == IndexVersionStatus.CURRENT.value,
    )
    return sa.or_(
        versions.c.status == IndexVersionStatus.CURRENT.value,
        sa.and_(versions.c.status == IndexVersionStatus.BUILDING.value, has_no_current),
    )


def _has_visible_version(state_condition: sa.ColumnElement[bool]) -> sa.ColumnElement[bool]:
    """볼 버전 가운데 색인 상태가 `state_condition`을 만족하는 것이 있다. 색인 상태 행이 없는 버전은
    칸이 모두 비므로 `states.c.status.is_(None)`으로 가린다."""
    versions = tables.index_versions
    states = tables.document_index_states
    members = tables.knowledge_base_groups
    visible = is_visible_version()
    return (
        sa.select(sa.literal(1))
        .select_from(
            members.join(
                versions, versions.c.knowledge_base_id == members.c.knowledge_base_id
            ).outerjoin(
                states,
                sa.and_(
                    states.c.document_id == _documents.c.id,
                    states.c.index_version_id == versions.c.id,
                ),
            )
        )
        .where(members.c.group_id == _documents.c.group_id, visible, state_condition)
        .correlate(_documents)
        .exists()
    )


def _has_unfinished_version() -> sa.ColumnElement[bool]:
    """볼 버전 가운데 색인이 `pending`이거나 색인 상태 행이 아직 없는 것이 있다."""
    status = tables.document_index_states.c.status
    return _has_visible_version(sa.or_(status.is_(None), status == IndexStateStatus.PENDING.value))


def _has_failed_version() -> sa.ColumnElement[bool]:
    failed = tables.document_index_states.c.status == IndexStateStatus.FAILED.value
    return _has_visible_version(failed)


def _has_ingesting_mark() -> sa.ColumnElement[bool]:
    """볼 버전에 문서를 '수집 중'으로 치는 반영 대기 표시가 있다
    (`DocumentCopyMark.keeps_document_ingesting`). 문서의 표시를 표시 표에서 찾아 버전과 그룹을
    잇는다."""
    marks = tables.search_copy_marks
    versions = tables.index_versions
    members = tables.knowledge_base_groups
    return (
        sa.select(sa.literal(1))
        .select_from(
            marks.join(versions, versions.c.id == marks.c.index_version_id).join(
                members, members.c.knowledge_base_id == versions.c.knowledge_base_id
            )
        )
        .where(
            marks.c.document_id == _documents.c.id,
            members.c.group_id == _documents.c.group_id,
            is_visible_version(),
            sa.or_(
                marks.c.left_by_chunk_change,
                marks.c.failure_code.in_(sorted(reason.value for reason in DOCUMENT_COPY_REASONS)),
            ),
        )
        .correlate(_documents)
        .exists()
    )


def _has_running_job() -> sa.ColumnElement[bool]:
    return sa.exists().where(
        tables.jobs.c.document_id == _documents.c.id,
        tables.jobs.c.status == JobStatus.RUNNING.value,
    )


def overall_statuses_condition(statuses: Collection[OverallStatus]) -> sa.ColumnElement[bool]:
    """그 화면 상태 가운데 하나인 문서를 고르는 조건. 지워지지 않은 상태 여섯을 모두 고르면(화면의
    "모든 상태") 상태마다의 조건을 이어 붙이지 않고 `_is_live()` 하나로 둔다. 상태는 문서를 빠짐없이
    나누므로 같은 문서가 나온다. 이어 붙인 조건은 PostgreSQL이 아주 비싼 질의로 어림해 JIT 컴파일에
    1초 넘게 쓰게 했다(CI의 e2e에서 문서 목록 응답이 1.8초였다)."""
    wanted = set(statuses)
    if wanted >= _LIVE_STATUSES:
        return sa.true() if OverallStatus.DELETED in wanted else _is_live()
    return sa.or_(*(overall_status_condition(status) for status in statuses))


def overall_status_condition(status: OverallStatus) -> sa.ColumnElement[bool]:
    """그 화면 상태인 문서를 고르는 조건. 상태 일곱은 서로 겹치지 않고 문서를 빠짐없이 나눈다."""
    row_status = _documents.c.status
    match status:
        case OverallStatus.DELETED:
            return ~_is_live()
        case OverallStatus.SKIPPED:
            return sa.and_(_is_live(), row_status == DocumentStatus.SKIPPED.value)
        case OverallStatus.WAITING:
            return sa.and_(
                _is_live(), row_status == DocumentStatus.RECEIVED.value, ~_has_running_job()
            )
        case OverallStatus.INGESTING:
            return sa.and_(
                _is_live(),
                sa.or_(
                    sa.and_(row_status == DocumentStatus.RECEIVED.value, _has_running_job()),
                    sa.and_(
                        row_status == DocumentStatus.PARSED.value,
                        sa.or_(
                            _has_unfinished_version(),
                            sa.and_(~_has_failed_version(), _has_ingesting_mark()),
                        ),
                    ),
                ),
            )
        case OverallStatus.FAILED:
            return sa.and_(
                _is_live(),
                sa.or_(
                    row_status == DocumentStatus.FAILED.value,
                    sa.and_(
                        row_status == DocumentStatus.PARSED.value,
                        ~_has_unfinished_version(),
                        _has_failed_version(),
                    ),
                ),
            )
        case OverallStatus.INDEXED:
            return sa.and_(
                _is_live(),
                row_status == DocumentStatus.PARSED.value,
                _has_visible_version(sa.true()),
                ~_has_unfinished_version(),
                ~_has_failed_version(),
                ~_has_ingesting_mark(),
            )
        case OverallStatus.NO_KNOWLEDGE_BASE:
            return sa.and_(
                _is_live(),
                row_status == DocumentStatus.PARSED.value,
                ~_has_visible_version(sa.true()),
            )
