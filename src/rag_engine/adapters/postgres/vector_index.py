"""`VectorIndex` 어댑터. 버전마다의 HNSW 부분 색인과 조각, 색인 상태, 검색 질의를 맡는다(명세
"데이터 모델과 스키마", "검색 흐름").

조각을 고치는 메서드 여덟은 고친 (문서, 버전)에 반영 대기 표시를 함께 남긴다. 살아 있는 버전의
조각을 고치는 SQL이 모두 여기 있으므로 부르는 쪽은 표시를 남기는 일을 잊을 수 없다(qdrant-search
명세 "반영 대기 표시"). 물러난 버전의 조각은 `IndexMaintenance`의 구현이 표시 없이 비운다. 새
메서드를 더하면 `tests/adapters/test_search_copy_marks.py`의 세 목록 가운데 하나에
넣는다.

벡터 열은 차원을 적지 않은 `vector`라서 색인은 버전마다 부분 표현식 색인이다. 질의도 같은 캐스트
`embedding::vector(D)`를 써야 이 색인을 탄다. 거리는 코사인이다.

검색 질의는 버전과 차원을 문장에 리터럴로 렌더링한다. PostgreSQL 18 문서의 부분 색인 절(11.8)은
색인의 술어를 계획 시점에 맞추므로 `index_version_id = $1`처럼 매개변수인 조건은 일반 계획에서 부분
색인을 쓰지 못한다. 문장 하나에 버전 하나가 들어가면 psycopg가 같은 문장을 다섯 번 넘게 돌려 서버에
준비시키고 일반 계획을 골라도 술어가 상수라 색인을 쓴다. 버전 UUID와 차원은 데이터베이스가 낸 UUID와
정수라 문자열에 바깥 글이 끼지 않는다. 질의 벡터와 키워드와 후보 수는 매개변수다.

삭제 보관함(`archived_chunks`)은 조각 표의 칸에 보관 시각만 더한 것이다. 보관(`archive_chunks`)은
문서의 조각을 삭제 보관함으로 옮기고, 되돌림(`restore_archived_chunks`)은 만든 내용 해시가 같은
보관 조각을 복사 칸을 문서의 지금 값으로 쓰며 검색 표로 복사한다.

조각을 고치는 메서드는 조각 표를 쓰기 전에, 표시를 남길 버전 행을 `FOR SHARE`(함께 읽는
잠금)로 ID 순으로 먼저 잡는다(qdrant-search 명세 "반영 대기 표시"). 버전을 바꾸거나 물릴 수 있는
작업 단위는 그 행을 `FOR NO KEY UPDATE`로 잡으므로(`Catalog.lock_live_index_versions`) 이 잠금과
서로를 기다린다. 조각을 먼저 쓰고 버전 행을 기다리면, 버전 행을 잡은 채 조각 표를 기다리는 일(조각을
옮기는 문서 삭제, 색인을 만드는 재색인 시작)과 서로를 기다린다. 한 작업 단위가 조각을 여러 번
쓰면서 잠그지 않은 지식베이스의 버전까지 고칠 수 있으면, 부르는 쪽이 첫 쓰기 전에 그 버전 행을
잡는다(`lock_for_group_change`).

보관(`archive_chunks`)도 복사 전에 따로 한 문장으로 그 문서의 조각이 가리키는 버전 행을 잡는다.
주인 없는 버전은 작업자가 조각을 비운 뒤 행을 지우는데, 잡지 않으면 읽을 때는 있던 버전 행이 복사
문장이 끝나기 전에 사라져 외래 키 검사가 실패한다(문장의 끝에서 검사한다, group-kb 명세 "일이 겹칠
때"). 문서를 지우는 작업 단위는 조각의 버전 행까지 `Catalog.lock_live_index_versions`로 먼저 잡아
둔다.

잠금의 차례는 원천 행, 그룹 행, 문서 행, 지식베이스 행, 색인 버전 행(ID 순), 사본의 상태
(`search_copies`), 반영 대기 표시(`search_copy_marks`)다. 작업 행을 잡는 자리는 길마다 다르다.

사본의 상태와 표시를 읽고 적는 일도 여기 있다. 버전 하나의 사본 상태나 표시 하나를 고치는
메서드는 그 버전의 `search_copies` 줄을 `FOR NO KEY UPDATE`로 먼저 잡는다. 남은 표시 모두를
고치는 문장은 다른 작업 단위가 잠근 표시를 건너뛴다. 이 메서드들은 조각 표를 고치지 않고,
표시를 남기는 것은 채우기를 시작하는 메서드(`try_start_copy_fill`)와 사본과 견줘 어긋난 문서를
적는 메서드(`leave_drift_marks`)다.
"""

import re
from collections import Counter
from collections.abc import AsyncGenerator, Collection, Iterable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from pydantic import BaseModel, JsonValue
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, aggregate_order_by, insert
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.catalog import index_version_of
from rag_engine.adapters.postgres.overall_status import (
    is_visible_version,
    of_deleted_source,
    overall_status_condition,
)
from rag_engine.domain.entities import (
    BlockKind,
    CandidateScan,
    Chunk,
    ChunkCheck,
    ChunkListing,
    ChunkLocation,
    ChunkSummary,
    ConfirmedChunk,
    ConfirmedChunks,
    DiagnosedHit,
    Document,
    DocumentStatus,
    FailedDocumentTally,
    FailureTally,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
    OverallStatus,
    ReindexMisses,
    SearchCandidates,
    SearchDiagnosis,
    SearchFilter,
    SearchHit,
    SearchQuery,
    StoredChunk,
)
from rag_engine.domain.errors import DOCUMENT_COPY_REASONS, CopyFailureReason, ErrorCode
from rag_engine.domain.search_copy import (
    SEARCH_COPY_FORMAT_VERSION,
    CopyChunk,
    CopyChunkValues,
    CopyMark,
    CopyTarget,
    CopyVersionReport,
    DocumentCopyMark,
)

_LIVE_STATUS: Final = " AND status IN ('building', 'current')"
_IN_ID_ORDER_SHARED: Final = " ORDER BY id FOR SHARE)"
# 고친 (문서, 버전)에 반영 대기 표시를 남기는 문장. 살아 있는 버전의 행을 UUID 차례로 함께 읽는
# 잠금으로 잡아, 버전을 물리는 작업 단위와 겹쳐도 물러난 버전에는 남지 않는다(qdrant-search 명세
# "반영 대기 표시"). 여러 줄은 문서, 버전의 UUID 차례로 쓴다. 이미 있는 표시는 번호를 새로 매기고
# 조각이 바뀌어 남은 표시라고만 고친다.
_LEAVE_MARKS: Final = sa.text(
    "WITH changed AS ("
    " SELECT document_id, index_version_id"
    " FROM unnest(CAST(:document_ids AS uuid[]), CAST(:index_version_ids AS uuid[]))"
    " AS t(document_id, index_version_id)),"
    " live AS MATERIALIZED ("
    " SELECT id FROM index_versions"
    " WHERE id IN (SELECT index_version_id FROM changed)"
    + _LIVE_STATUS
    + _IN_ID_ORDER_SHARED
    + " INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
    " left_by_chunk_change, first_marked_at)"
    " SELECT changed.document_id, changed.index_version_id, false, true, now()"
    " FROM changed JOIN live ON live.id = changed.index_version_id"
    " ORDER BY changed.document_id, changed.index_version_id"
    " ON CONFLICT (document_id, index_version_id)"
    # 적혀 있던 까닭은 둔다. 그 문서만의 거절이면 적은 때만 비운다. 바뀐 내용은 아직 넣어 본 적이
    # 없어, 1분을 기다리지 않고 다시 넣고 `ingest --wait`도 옛 거절로 끝내지 않는다.
    " DO UPDATE SET number = excluded.number, left_by_chunk_change = true,"
    " failed_at = CASE WHEN search_copy_marks.failure_code = ANY(CAST(:own_reasons AS text[]))"
    " THEN NULL ELSE search_copy_marks.failed_at END"
)

# 색인 작업이 조각 표를 바꾸기 전에 사본에 새 조각을 넣으려고 남기는 표시. 조각이 바뀌어 남은
# 것이 아니라고 적고, 이미 있는 표시는 번호만 새로 매긴다.
_LEAVE_INSERT_MARKS: Final = sa.text(
    "WITH live AS MATERIALIZED ("
    " SELECT id FROM index_versions"
    " WHERE id = ANY(CAST(:index_version_ids AS uuid[]))"
    + _LIVE_STATUS
    + _IN_ID_ORDER_SHARED
    + " INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
    " left_by_chunk_change, first_marked_at)"
    " SELECT CAST(:document_id AS uuid), id, false, false, now() FROM live ORDER BY id"
    " ON CONFLICT (document_id, index_version_id)"
    " DO UPDATE SET number = excluded.number"
    " RETURNING index_version_id, number"
)
# 사본을 새로 채울 때 조각이 있는 문서마다 채우기가 남긴 표시를 남기는 문장. 이미 있던 표시도
# 채우기가 남긴 것으로 바꾸고 적혀 있던 까닭을 비운다. 옛 사본에 넣다 적은 까닭이기 때문이다.
_LEAVE_FILL_MARKS: Final = sa.text(
    "INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,"
    " left_by_chunk_change, first_marked_at)"
    " SELECT DISTINCT document_id, CAST(:index_version_id AS uuid), true, false,"
    " CAST(:now AS timestamptz)"
    " FROM chunks WHERE index_version_id = :index_version_id ORDER BY document_id"
    " ON CONFLICT (document_id, index_version_id)"
    " DO UPDATE SET number = excluded.number, left_by_filling = true,"
    " failure_code = NULL, failed_at = NULL"
)
# 반영할 수 있는 표시의 조건. 쓸 수 있는 사본이 있는 버전의 것이고, 그 문서만의 거절은 적힌 뒤
# `:retry_before`가 지났거나 거절당한 내용을 읽은 뒤에 조각이 바뀌었다(적은 때가 비었다).
_REFLECTABLE: Final = (
    " FROM search_copy_marks m"
    " JOIN search_copies c ON c.index_version_id = m.index_version_id"
    " WHERE c.format_version = :format_version AND c.collection_created_at IS NOT NULL"
    " AND (m.failure_code IS NULL OR m.failure_code <> ALL(CAST(:own_reasons AS text[]))"
    " OR m.failed_at IS NULL OR m.failed_at <= :retry_before)"
)
_LIST_MARKED_DOCUMENTS: Final = sa.text(
    "SELECT m.document_id" + _REFLECTABLE + " GROUP BY m.document_id ORDER BY min(m.number)"
    " LIMIT :limit"
)
_LIST_REFLECTABLE_MARKS: Final = sa.text(
    "SELECT m.index_version_id, c.copy_id, m.number"
    + _REFLECTABLE
    + " AND m.document_id = :document_id ORDER BY m.index_version_id"
)
# 조각 표에 쓴 (그룹, 갱신일)이 사본에 넣은 값에 모두 들 때만 지운다.
_DELETE_MARK: Final = sa.text(
    "DELETE FROM search_copy_marks AS m"
    " WHERE m.document_id = :document_id AND m.index_version_id = :index_version_id"
    " AND m.number = :number"
    " AND NOT EXISTS (SELECT 1 FROM chunks c"
    " WHERE c.document_id = m.document_id AND c.index_version_id = m.index_version_id"
    " AND NOT EXISTS (SELECT 1 FROM"
    " unnest(CAST(:group_ids AS uuid[]), CAST(:updated_ats AS timestamptz[]))"
    " AS w(group_id, updated_at)"
    " WHERE w.group_id = c.group_id AND w.updated_at = c.updated_at))"
    " RETURNING m.document_id"
)
# 남은 표시 모두를 고치는 두 문장은 여러 문서의 표시를 잡는 작업 단위(그룹 옮기기)를 기다리지
# 않는다. 기다리면 서로를 기다릴 수 있다. 건너뛴 표시에는 다음 차례에 적힌다.
_FAIL_ALL_MARKS: Final = sa.text(
    "UPDATE search_copy_marks AS m SET failure_code = :reason, failed_at = :now FROM ("
    " SELECT document_id, index_version_id FROM search_copy_marks"
    " WHERE failure_code IS NULL OR (failure_code <> :reason"
    " AND failure_code <> ALL(CAST(:own_reasons AS text[])))"
    " ORDER BY document_id, index_version_id FOR UPDATE SKIP LOCKED) AS t"
    " WHERE m.document_id = t.document_id AND m.index_version_id = t.index_version_id"
)
_CLEAR_MARK_FAILURES: Final = sa.text(
    "UPDATE search_copy_marks AS m SET failure_code = NULL, failed_at = NULL FROM ("
    " SELECT document_id, index_version_id FROM search_copy_marks"
    " WHERE failure_code = ANY(CAST(:reasons AS text[]))"
    " ORDER BY document_id, index_version_id FOR UPDATE SKIP LOCKED) AS t"
    " WHERE m.document_id = t.document_id AND m.index_version_id = t.index_version_id"
)


def _only_rejected_values_left(counted: str) -> str:
    """사본의 줄 `c`의 버전에서, `counted`로 좁힌 표시 가운데 '값이 잘못됨'을 빼고 남은 것이
    없는지의 조건이다. 뺀 것이 있으면 조각이 있는 문서 가운데 표시가 없는 것(사본에 들어간 문서)이
    하나는 있어야 한다. 없으면 요청의 모양이 통째로 틀린 것이라 빈 사본으로 답하게 된다. 다
    채웠는지와 버전을 바꿀지가 같은 기준을 쓴다(qdrant-search 명세 "사본 채우기", "버전 전환과
    물러난 버전 정리")."""
    marks = (
        f"SELECT 1 FROM search_copy_marks m WHERE m.index_version_id = c.index_version_id{counted}"
    )
    return (
        f" AND NOT EXISTS ({marks} AND m.failure_code IS DISTINCT FROM :invalid)"
        f" AND (NOT EXISTS ({marks} AND m.failure_code = :invalid)"
        " OR EXISTS (SELECT 1 FROM chunks h WHERE h.index_version_id = c.index_version_id"
        " AND NOT EXISTS (SELECT 1 FROM search_copy_marks x"
        " WHERE x.index_version_id = h.index_version_id AND x.document_id = h.document_id)))"
    )


_MARK_COPY_FILLED: Final = sa.text(
    "UPDATE search_copies AS c SET filled_at = :now"
    " WHERE c.index_version_id = :index_version_id"
    " AND c.collection_created_at IS NOT NULL AND c.filled_at IS NULL"
    + _only_rejected_values_left(" AND m.left_by_filling")
    + " RETURNING c.fill_started_at"
)
# 전환 검사의 ③. 조각이 없는 버전은 사본을 기다리지 않는다. 조각이 있으면 다 채운 사본이 있고,
# 채우기가 남긴 것이 아닌 표시까지 '값이 잘못됨'을 빼고는 남지 않아야 한다.
_COPY_CAUGHT_UP: Final = sa.text(
    "SELECT NOT EXISTS (SELECT 1 FROM chunks WHERE index_version_id = :index_version_id)"
    " OR EXISTS (SELECT 1 FROM search_copies c"
    " WHERE c.index_version_id = :index_version_id"
    " AND c.format_version = :format_version AND c.filled_at IS NOT NULL"
    + _only_rejected_values_left("")
    + ")"
)
_OWN_REASONS: Final = sorted(reason.value for reason in DOCUMENT_COPY_REASONS)
# RRF의 순위 상수(명세 "검색 흐름"). 점수는 `1/(60+순위)`의 합이다.
_RRF_RANK_CONSTANT: Final = 60
# 한 `INSERT` 문장에 넣는 조각 수. 바인딩 값이 문장당 65535개까지이고 조각 하나가 열넷쯤 쓴다.
_INSERT_BATCH_CHUNKS: Final = 1000


def _word_counts_of(vector: str) -> str:
    """tsvector의 낱말마다 그 낱말이 나온 위치의 수가 나온 횟수다. 낱말이 없으면 집계가 NULL이라
    빈 객체로 바꾼다."""
    return (
        "(SELECT coalesce(jsonb_object_agg(u.lexeme, cardinality(u.positions)), '{}'::jsonb)"
        f" FROM unnest({vector}) AS u)"
    )


_WORD_COUNTS: Final = sa.literal_column(_word_counts_of("chunks.keywords"), type_=JSONB)
# 키워드 글을 조각 표의 키워드 칸과 같은 함수로 바꿔 낱말마다의 횟수를 센다.
_COUNT_WORDS: Final = sa.text(
    "SELECT "
    + _word_counts_of("to_tsvector('simple', t.keyword_text)")
    + " AS words"
    + " FROM unnest(CAST(:keyword_texts AS text[])) WITH ORDINALITY AS t(keyword_text, position)"
    + " ORDER BY t.position"
).columns(words=JSONB)


def version_index_name(index_version_id: UUID) -> str:
    return f"ix_chunks_hnsw_{index_version_id.hex}"


def _tsquery(tokens: Sequence[str]) -> str:
    """토큰을 따옴표로 감싸 OR로 잇는다. 따옴표 안의 `'`와 `\\`는 겹쳐 쓴다."""
    quoted = ("'" + token.replace("\\", "\\\\").replace("'", "''") + "'" for token in tokens)
    return " | ".join(quoted)


def _vector_literal(vector: Sequence[float]) -> str:
    return "[" + ",".join(repr(value) for value in vector) + "]"


@dataclass(frozen=True, slots=True)
class _CandidateParts:
    """`search_sql`과 `diagnosis_sql`이 함께 쓰는 뼈대. 벡터 쪽과 키워드 쪽의 CTE, 둘을 잇는 글,
    조각 id와 RRF 점수와 키워드 순위와 키워드 점수를 내는 식이다. 두 문장이 다른 곳은 단계의 순위와
    점수를 고르는 칸, 합친 뒤의 자르기, 마지막 `SELECT`다(명세 "진단용 검색과 단계")."""

    ctes: list[str]
    joined: str
    chunk_id: str
    score: str
    keyword_rank: str
    keyword_score: str


def _candidate_parts(query: SearchQuery) -> _CandidateParts:
    version = query.index_version_id
    knowledge_base = query.knowledge_base_id
    vector_expression = f"c.embedding::vector({query.dimensions})"
    # 볼 수 없는 문서의 조각을 내지 않는 방어 조건이다. 조각에 복사한 그룹이 지식베이스의 그룹
    # 집합에 든다(원칙 V).
    in_groups = (
        "c.group_id IN (SELECT group_id FROM knowledge_base_groups"
        f" WHERE knowledge_base_id = '{knowledge_base}')"
    )
    filters = _filter_conditions(query.filter)
    ctes = [
        "vec AS (SELECT c.id,"
        f" {vector_expression} <=> CAST(:vector AS vector) AS distance,"
        f" row_number() OVER (ORDER BY {vector_expression} <=> CAST(:vector AS vector)) AS rank"
        f" FROM chunks c WHERE c.index_version_id = '{version}' AND {in_groups}{filters}"
        f" ORDER BY {vector_expression} <=> CAST(:vector AS vector) LIMIT :candidates)"
    ]
    if not query.keywords:
        return _CandidateParts(
            ctes=ctes,
            joined="vec",
            chunk_id="vec.id",
            score=f"1.0 / ({_RRF_RANK_CONSTANT} + vec.rank)",
            keyword_rank="CAST(NULL AS bigint)",
            keyword_score="CAST(NULL AS float8)",
        )
    ctes.append(
        "kw AS (SELECT c.id,"
        " ts_rank_cd(c.keywords, q.query) AS relevance,"
        " row_number() OVER (ORDER BY ts_rank_cd(c.keywords, q.query) DESC, c.id) AS rank"
        " FROM chunks c, to_tsquery('simple', :keywords) AS q(query)"
        f" WHERE c.index_version_id = '{version}' AND c.keywords @@ q.query"
        f" AND {in_groups}{filters}"
        " ORDER BY ts_rank_cd(c.keywords, q.query) DESC, c.id LIMIT :candidates)"
    )
    return _CandidateParts(
        ctes=ctes,
        joined="vec FULL OUTER JOIN kw ON vec.id = kw.id",
        chunk_id="COALESCE(vec.id, kw.id)",
        score=(
            f"COALESCE(1.0 / ({_RRF_RANK_CONSTANT} + vec.rank), 0)"
            f" + COALESCE(1.0 / ({_RRF_RANK_CONSTANT} + kw.rank), 0)"
        ),
        keyword_rank="kw.rank",
        keyword_score="kw.relevance::float8",
    )


def _final_select(query: SearchQuery, extra_columns: str, order_by: str) -> str:
    """합친 `fused` CTE에 조각, 문서, 원천, 그룹의 칸을 붙이고 질의한 버전이 현재 버전인지 읽는
    마지막 `SELECT`. 후보가 없어도 `is_current`를 읽도록 한 줄은 늘 나온다.

    지움 표시가 선 원천의 조각은 안쪽 `JOIN`에서 빠진다(원천을 지운 순간부터 그 원천의 문서는 지워진
    문서로 읽힌다. 후보를 뽑는 질의는 조각 표만 읽는다). 안쪽 결과를 `LEFT JOIN`으로 붙여 한 줄을
    늘 내므로 후보가 모두 빠져도 `is_current`를 읽는다. `order_by`는 안쪽 칸 이름(`r.`)으로
    적는다."""
    return (
        f" SELECT (SELECT current_index_version_id = '{query.index_version_id}'"
        f" FROM knowledge_bases WHERE id = '{query.knowledge_base_id}') AS is_current, r.*"
        " FROM (SELECT 1) AS one LEFT JOIN ("
        "SELECT c.id, c.document_id, s.name AS source, d.key, d.title, c.text, c.location,"
        " c.updated_at, c.effective_date, c.access_groups, d.metadata, f.score,"
        " c.group_id, g.name AS group_name"
        + extra_columns
        + " FROM fused f JOIN chunks c ON c.id = f.id"
        " JOIN documents d ON d.id = c.document_id"
        " JOIN groups g ON g.id = c.group_id"
        " JOIN sources s ON s.id = d.source_id AND s.deleted_at IS NULL"
        ") r ON true"
        f" ORDER BY {order_by}"
    )


def search_sql(query: SearchQuery) -> str:
    """후보를 모으는 문장. 매개변수는 `:vector`, `:candidates`, 키워드가 있을 때의 `:keywords`다."""
    parts = _candidate_parts(query)
    fused = (
        f"fused AS (SELECT {parts.chunk_id} AS id, ({parts.score})::float8 AS score"
        f" FROM {parts.joined} ORDER BY score DESC, id LIMIT :candidates)"
    )
    return f"WITH {', '.join([*parts.ctes, fused])}" + _final_select(
        query, "", "r.score DESC NULLS LAST, r.id"
    )


def diagnosis_sql(query: SearchQuery, scan: CandidateScan) -> str:
    """진단용 문장. 벡터와 키워드 후보의 합집합을 자르지 않고 단계마다의 순위와 점수를 싣는다.
    점수가 같은 줄은 `search_sql`과 같은 규칙(조각 id 순)으로 끊어 `fused_rank`를 매긴다. 매개변수는
    `search_sql`과 같다.

    글 앞에 `scan`을 적은 주석을 붙인다. 계획을 고르는 `enable_indexscan`은 `SET LOCAL`이라 문장
    글에 나타나지 않는다. psycopg는 같은 문장을 다섯 번 넘게 돌리면 서버에 준비시키고 서버는 그 뒤
    일반 계획을 쓰는데, 일반 계획은 그 설정이 바뀌어도 다시 짜지 않는다. 두 계획이 같은 글을 쓰면
    한쪽 계획이 다른 쪽 호출에 눌러앉아 `EXACT`가 색인을 탄다(같은 연결에서 번갈아 불러 재현했다).
    주석이 다르면 서버가 다른 문장으로 준비시켜 계획이 `scan`마다 따로 굳는다."""
    parts = _candidate_parts(query)
    scored = (
        f"scored AS (SELECT {parts.chunk_id} AS id, ({parts.score})::float8 AS score,"
        f" vec.rank AS vector_rank, {parts.keyword_rank} AS keyword_rank,"
        " (1 - vec.distance)::float8 AS vector_score,"
        f" {parts.keyword_score} AS keyword_score FROM {parts.joined})"
    )
    fused = (
        "fused AS (SELECT id, score, vector_rank, keyword_rank, vector_score, keyword_score,"
        " row_number() OVER (ORDER BY score DESC, id) AS fused_rank FROM scored)"
    )
    return (
        f"/* scan={scan.value} */ WITH {', '.join([*parts.ctes, scored, fused])}"
        + _final_select(
            query,
            ", c.ordinal, f.vector_rank, f.keyword_rank, f.fused_rank,"
            " f.vector_score, f.keyword_score",
            "r.fused_rank NULLS LAST, r.id",
        )
    )


def _filter_conditions(search_filter: SearchFilter) -> str:
    """사용자가 주는 필터를 두 쪽의 `WHERE`에 더하는 조건. 값은 모두 매개변수이고 필터가 비면 빈
    글이다. 그룹 집합의 방어 조건은 필터가 아니라 늘 든다."""
    conditions: list[str] = []
    if search_filter.group_ids is not None:
        conditions.append("c.group_id = ANY(CAST(:group_ids AS uuid[]))")
    if search_filter.updated_after is not None:
        conditions.append("c.updated_at >= :updated_after")
    if search_filter.updated_before is not None:
        conditions.append("c.updated_at < :updated_before")
    return "".join(f" AND {condition}" for condition in conditions)


def _search_parameters(query: SearchQuery) -> dict[str, object]:
    parameters: dict[str, object] = {
        "vector": _vector_literal(query.vector),
        "candidates": query.candidates,
    }
    if query.keywords:
        parameters["keywords"] = _tsquery(query.keywords)
    return {**parameters, **_filter_parameters(query.filter)}


def _filter_parameters(search_filter: SearchFilter) -> dict[str, object]:
    """`_filter_conditions`가 쓰는 매개변수."""
    parameters: dict[str, object] = {}
    if search_filter.group_ids is not None:
        parameters["group_ids"] = list(search_filter.group_ids)
    if search_filter.updated_after is not None:
        parameters["updated_after"] = search_filter.updated_after
    if search_filter.updated_before is not None:
        parameters["updated_before"] = search_filter.updated_before
    return parameters


def _confirm_sql(search_filter: SearchFilter) -> str:
    """검색 저장소에서 받은 조각을 확인하고 글을 읽는 문장(qdrant-search 명세 "검색 한 번의 차례").
    Qdrant에서 받은 조각을 내도 되는지 가리는 조건은 이 문장 한 곳에 있다. 옛 PostgreSQL 검색(부르는
    곳이 없고 qdrant-search 19가 지운다)은 자기 문장을 쓴다. 매개변수는 `:version`,
    `:knowledge_base`, `:chunk_ids`와 `_filter_conditions`의 것이다.

    받은 UUID마다 조각 표를 따로 찾는다. `OFFSET 0`이 안쪽 질의를 바깥에 합치지 않게 막으므로,
    버전 같은 조건을 보고 그 버전의 조각을 모두 읽는 계획을 고를 수 없다. 조각이 20,000개면 통계가
    없어도 기본 키 색인으로 찾는다. 바깥의 `LEFT JOIN`은 지나는 조각이 없어도 `is_current`를 읽게
    한다."""
    return (
        "SELECT (SELECT current_index_version_id = CAST(:version AS uuid)"
        " FROM knowledge_bases WHERE id = CAST(:knowledge_base AS uuid)) AS is_current, r.*"
        " FROM (SELECT 1) AS one LEFT JOIN ("
        "SELECT c.id, c.document_id, s.name AS source, d.key, d.title, c.text, c.location,"
        " c.updated_at, c.effective_date, c.access_groups, d.metadata, c.group_id,"
        " g.name AS group_name, c.ordinal"
        " FROM unnest(CAST(:chunk_ids AS uuid[])) AS f(id)"
        " CROSS JOIN LATERAL (SELECT * FROM chunks WHERE chunks.id = f.id OFFSET 0) AS c"
        " JOIN documents d ON d.id = c.document_id"
        " JOIN groups g ON g.id = c.group_id"
        " JOIN sources s ON s.id = d.source_id AND s.deleted_at IS NULL"
        " WHERE c.index_version_id = CAST(:version AS uuid)"
        " AND c.group_id IN (SELECT group_id FROM knowledge_base_groups"
        " WHERE knowledge_base_id = CAST(:knowledge_base AS uuid))"
        f"{_filter_conditions(search_filter)}"
        ") r ON true"
    )


def _confirm_parameters(check: ChunkCheck) -> dict[str, object]:
    return {
        "version": check.index_version_id,
        "knowledge_base": check.knowledge_base_id,
        "chunk_ids": list(check.chunk_ids),
        **_filter_parameters(check.filter),
    }


class _LocationJson(BaseModel):
    """`chunks.location`(jsonb)의 모양. 읽고 쓰는 길이 하나라 모양이 어긋나지 않는다."""

    page: int | None
    section: list[str]
    block_kind: BlockKind
    block_range: tuple[int, int]


def _location(value: object) -> ChunkLocation:
    parsed = _LocationJson.model_validate(value)
    return ChunkLocation(
        page=parsed.page,
        section=tuple(parsed.section),
        block_kind=parsed.block_kind,
        block_range=parsed.block_range,
    )


def _location_json(location: ChunkLocation) -> dict[str, JsonValue]:
    return _LocationJson(
        page=location.page,
        section=list(location.section),
        block_kind=location.block_kind,
        block_range=location.block_range,
    ).model_dump(mode="json")


def _chunk_row(chunk: Chunk) -> dict[str, object]:
    return {
        "id": chunk.id,
        "document_id": chunk.document_id,
        "index_version_id": chunk.index_version_id,
        "ordinal": chunk.ordinal,
        "text": chunk.text,
        "token_count": chunk.token_count,
        "location": _location_json(chunk.location),
        "embedding": list(chunk.embedding),
        "keywords": _keyword_vector(chunk.keyword_text),
        "source_content_hash": chunk.source_content_hash,
        "group_id": chunk.group_id,
        "updated_at": chunk.updated_at,
        "effective_date": chunk.effective_date,
        "access_groups": list(chunk.access_groups),
    }


def _keyword_vector(keyword_text: str) -> sa.ColumnElement[object]:
    """조각의 키워드 칸을 만드는 함수. 질의의 낱말도 이 함수로 쪼개야 같은 글자가 같은 낱말이
    된다."""
    return sa.func.to_tsvector(sa.literal_column("'simple'"), sa.cast(keyword_text, sa.Text))


def _sql_literal(value: object) -> str:
    """일반 계획을 보는 시험용 문장에 매개변수 값을 박는다. 값은 이 모듈이 만든 글과 정수뿐이다."""
    if isinstance(value, int):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _unbuilt_failure(index_version_id: UUID) -> tuple[sa.ColumnElement[bool], ...]:
    """색인 상태 행의 조건. 그 버전에 실패로 적혔고 옛 설정이 아닌 조각이 없는 문서다. 재색인
    기록의 두 수와 `reindex_misses`에 넣는 문서가 같은 조건을 쓴다."""
    states = tables.document_index_states
    chunks = tables.chunks
    return (
        states.c.index_version_id == index_version_id,
        states.c.status == IndexStateStatus.FAILED.value,
        ~sa.exists().where(
            chunks.c.document_id == states.c.document_id,
            chunks.c.index_version_id == index_version_id,
            ~chunks.c.old_settings,
        ),
    )


class PostgresVectorIndex:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def create_version_index(self, version: IndexVersion) -> None:
        # DDL은 바인딩 값을 받지 못한다. 차원은 정수, 버전은 UUID라 문자열에 바깥 글이 끼지 않는다.
        await self._connection.execute(
            sa.text(
                f'CREATE INDEX "{version_index_name(version.id)}" ON chunks'
                f" USING hnsw ((embedding::vector({version.embedding_dimensions}))"
                " vector_cosine_ops)"
                f" WHERE index_version_id = '{version.id}'"
            )
        )

    async def has_version_index(self, index_version_id: UUID) -> bool:
        found = await self._connection.scalar(
            sa.select(sa.func.to_regclass(version_index_name(index_version_id)).is_not(None))
        )
        return bool(found)

    async def delete_chunks_outside_groups(
        self, knowledge_base_id: UUID, index_version_ids: Sequence[UUID], limit: int
    ) -> int:
        # 이 메서드는 문서 행을 잠그지 않고 조각을 지워, 문서를 지우는 작업 단위와도 이 잠금으로
        # 차례를 맞춘다.
        await self._share_versions(tables.index_versions.c.id.in_(index_version_ids))
        chunks = tables.chunks
        members = sa.select(tables.knowledge_base_groups.c.group_id).where(
            tables.knowledge_base_groups.c.knowledge_base_id == knowledge_base_id
        )
        batch = (
            sa.select(chunks.c.id)
            .where(
                chunks.c.index_version_id.in_(index_version_ids), chunks.c.group_id.not_in(members)
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        result = await self._connection.execute(
            sa.delete(chunks)
            .where(chunks.c.id.in_(batch))
            .returning(chunks.c.document_id, chunks.c.index_version_id)
        )
        removed = result.all()
        await self._leave_marks((row.document_id, row.index_version_id) for row in removed)
        return len(removed)

    async def _leave_marks(self, changed: Iterable[tuple[UUID, UUID]]) -> None:
        """조각을 고친 (문서, 버전)마다 반영 대기 표시를 남긴다. 조각을 고치는 메서드가 고친 것을
        모두 넘긴다. 고친 것이 없으면 아무것도 하지 않는다."""
        pairs = sorted(set(changed))
        if pairs:
            await self._connection.execute(
                _LEAVE_MARKS,
                {
                    "document_ids": [document_id for document_id, _ in pairs],
                    "index_version_ids": [version_id for _, version_id in pairs],
                    "own_reasons": _OWN_REASONS,
                },
            )

    async def replace_chunks(
        self, document_id: UUID, index_version_id: UUID, chunks: Sequence[Chunk]
    ) -> None:
        await self._share_versions(tables.index_versions.c.id == index_version_id)
        removed = await self._delete_chunks_unmarked(document_id, index_version_id)
        # 키워드 칸은 SQL 함수 식이라 행마다 값을 나르는 `executemany`가 아니라 여러 행 `VALUES`로
        # 넣는다. 한 문장의 바인딩 값은 65535개까지이고 조각 하나가 열넷쯤 쓰므로 묶음으로 나눠
        # 넣는다. 같은 작업 단위 안이라 문서 단위 원자 교체는 그대로다.
        for start in range(0, len(chunks), _INSERT_BATCH_CHUNKS):
            await self._connection.execute(
                sa.insert(tables.chunks).values(
                    [_chunk_row(chunk) for chunk in chunks[start : start + _INSERT_BATCH_CHUNKS]]
                )
            )
        if removed or chunks:
            await self._leave_marks([(document_id, index_version_id)])

    async def update_chunk_copies(self, document: Document) -> None:
        await self._lock_chunk_versions(document.id)
        result = await self._connection.execute(
            sa.update(tables.chunks)
            .where(tables.chunks.c.document_id == document.id)
            .values(
                group_id=document.group_id,
                updated_at=document.updated_at,
                effective_date=document.effective_date,
                access_groups=list(document.access_groups),
            )
            .returning(tables.chunks.c.index_version_id)
        )
        await self._leave_marks((document.id, version_id) for version_id in result.scalars())

    async def set_archived_chunk_group(self, document_id: UUID, group_id: UUID) -> None:
        await self._connection.execute(
            sa.update(tables.archived_chunks)
            .where(tables.archived_chunks.c.document_id == document_id)
            .values(group_id=group_id)
        )

    async def _delete_chunks_unmarked(
        self, document_id: UUID, index_version_id: UUID | None
    ) -> set[UUID]:
        """문서의 조각을 지우고 조각이 지워진 버전을 낸다. 표시는 부른 쪽이 남긴다."""
        conditions = [tables.chunks.c.document_id == document_id]
        if index_version_id is not None:
            conditions.append(tables.chunks.c.index_version_id == index_version_id)
        result = await self._connection.execute(
            sa.delete(tables.chunks).where(*conditions).returning(tables.chunks.c.index_version_id)
        )
        return set(result.scalars())

    async def delete_chunks(self, document_id: UUID, index_version_id: UUID | None) -> None:
        await self._lock_chunk_versions(document_id, index_version_id)
        removed = await self._delete_chunks_unmarked(document_id, index_version_id)
        await self._leave_marks((document_id, version_id) for version_id in removed)

    async def delete_stale_chunks(
        self, document_id: UUID, index_version_id: UUID, content_hash: str
    ) -> None:
        await self._lock_chunk_versions(document_id, index_version_id)
        chunks = tables.chunks
        result = await self._connection.execute(
            sa.delete(chunks)
            .where(
                chunks.c.document_id == document_id,
                chunks.c.index_version_id == index_version_id,
                chunks.c.source_content_hash != content_hash,
            )
            .returning(chunks.c.index_version_id)
        )
        await self._leave_marks((document_id, version_id) for version_id in result.scalars())

    async def copy_chunks_as_old_settings(
        self, document_id: UUID, from_version_id: UUID, to_version_id: UUID, content_hash: str
    ) -> None:
        await self._share_versions(tables.index_versions.c.id == to_version_id)
        chunks = tables.chunks
        names = [column.name for column in chunks.c]
        replaced = {
            "id": sa.func.uuidv7(),
            "index_version_id": sa.cast(sa.literal(to_version_id), chunks.c.index_version_id.type),
            "old_settings": sa.true(),
        }
        result = await self._connection.execute(
            sa.insert(chunks)
            .from_select(
                names,
                sa.select(*(replaced.get(name, chunks.c[name]) for name in names)).where(
                    chunks.c.document_id == document_id,
                    chunks.c.index_version_id == from_version_id,
                    chunks.c.source_content_hash == content_hash,
                ),
                include_defaults=False,
            )
            .returning(chunks.c.index_version_id)
        )
        await self._leave_marks((document_id, version_id) for version_id in result.scalars())

    async def has_newly_built_chunks(self, index_version_id: UUID) -> bool:
        chunks = tables.chunks
        states = tables.document_index_states
        found = await self._connection.scalar(
            sa.select(
                sa.exists().where(
                    chunks.c.index_version_id == index_version_id,
                    ~chunks.c.old_settings,
                    states.c.index_version_id == index_version_id,
                    states.c.document_id == chunks.c.document_id,
                )
            )
        )
        return bool(found)

    async def count_unbuilt_failures(self, index_version_id: UUID) -> list[FailureTally]:
        states = tables.document_index_states
        chunks = tables.chunks
        of_document = (
            chunks.c.document_id == states.c.document_id,
            chunks.c.index_version_id == index_version_id,
        )
        documents = (
            sa.select(
                states.c.error_code,
                sa.exists().where(*of_document).label("searchable"),
            )
            .where(*_unbuilt_failure(index_version_id))
            .subquery()
        )
        rows = await self._connection.execute(
            sa.select(documents.c.error_code, documents.c.searchable, sa.func.count()).group_by(
                documents.c.error_code, documents.c.searchable
            )
        )
        return [
            FailureTally(None if code is None else ErrorCode(code), searchable, count)
            for code, searchable, count in rows
        ]

    async def record_reindex_misses(
        self, index_version_id: UUID, model_replaced_version_id: UUID | None
    ) -> None:
        states = tables.document_index_states
        chunks = tables.chunks
        documents = tables.documents
        by_model: sa.ColumnElement[bool] = sa.false()
        if model_replaced_version_id is not None:
            by_model = sa.exists().where(
                chunks.c.document_id == documents.c.id,
                chunks.c.index_version_id == model_replaced_version_id,
                chunks.c.source_content_hash == documents.c.content_hash,
            )
        await self._connection.execute(
            insert(tables.reindex_misses).from_select(
                ["document_id", "index_version_id", "content_hash", "by_model"],
                sa.select(
                    states.c.document_id,
                    states.c.index_version_id,
                    documents.c.content_hash,
                    by_model,
                )
                .join(documents, documents.c.id == states.c.document_id)
                .where(*_unbuilt_failure(index_version_id)),
                include_defaults=False,
            )
        )

    async def delete_reindex_miss(self, document_id: UUID, index_version_id: UUID) -> None:
        misses = tables.reindex_misses
        await self._connection.execute(
            sa.delete(misses).where(
                misses.c.document_id == document_id,
                misses.c.index_version_id == index_version_id,
            )
        )

    async def is_missing_by_model(
        self, document_id: UUID, index_version_id: UUID, content_hash: str
    ) -> bool:
        misses = tables.reindex_misses
        found = await self._connection.scalar(
            sa.select(
                sa.exists().where(
                    misses.c.document_id == document_id,
                    misses.c.index_version_id == index_version_id,
                    misses.c.content_hash == content_hash,
                    misses.c.by_model,
                )
            )
        )
        return bool(found)

    async def count_reindex_misses(self, index_version_id: UUID) -> ReindexMisses:
        misses = tables.reindex_misses
        states = tables.document_index_states
        chunks = tables.chunks
        documents = tables.documents
        searchable = sa.exists().where(
            chunks.c.document_id == misses.c.document_id,
            chunks.c.index_version_id == index_version_id,
        )
        by_model = sa.and_(misses.c.by_model, misses.c.content_hash == documents.c.content_hash)
        counted = (
            sa.select(searchable.label("searchable"), by_model.label("by_model"))
            .select_from(misses)
            .join(
                states,
                sa.and_(
                    states.c.document_id == misses.c.document_id,
                    states.c.index_version_id == misses.c.index_version_id,
                ),
            )
            .join(documents, documents.c.id == misses.c.document_id)
            .where(
                misses.c.index_version_id == index_version_id,
                states.c.status == IndexStateStatus.FAILED.value,
                documents.c.deleted_at.is_(None),
                ~of_deleted_source(),
            )
            .subquery()
        )
        row = (
            await self._connection.execute(
                sa.select(
                    sa.func.count().filter(counted.c.searchable),
                    sa.func.count().filter(~counted.c.searchable),
                    sa.func.count().filter(~counted.c.searchable, counted.c.by_model),
                ).select_from(counted)
            )
        ).one()
        return ReindexMisses(searchable=row[0], missing=row[1], missing_by_model=row[2])

    async def tally_failed_documents(self) -> list[FailedDocumentTally]:
        documents = tables.documents
        versions = tables.index_versions
        states = tables.document_index_states
        members = tables.knowledge_base_groups
        knowledge_bases = tables.knowledge_bases
        chunks = tables.chunks
        misses = tables.reindex_misses
        # 볼 버전마다 한 줄이고, 볼 버전이 없는 문서는 버전 칸이 빈 한 줄이다.
        visible_versions = members.join(
            versions,
            sa.and_(
                versions.c.knowledge_base_id == members.c.knowledge_base_id, is_visible_version()
            ),
        ).join(knowledge_bases, knowledge_bases.c.id == versions.c.knowledge_base_id)
        has_chunks = sa.exists().where(
            chunks.c.document_id == documents.c.id, chunks.c.index_version_id == versions.c.id
        )
        # 누락은 새 색인으로 바꿀 때만 적으므로 만드는 중인 버전은 모델 때문이라고 하지 않는다.
        missed_by_model = sa.and_(
            versions.c.status == IndexVersionStatus.CURRENT.value,
            sa.exists().where(
                misses.c.document_id == documents.c.id,
                misses.c.index_version_id == versions.c.id,
                misses.c.content_hash == documents.c.content_hash,
                misses.c.by_model,
            ),
        )

        def state_of(column: sa.ColumnElement[str]) -> sa.ScalarSelect[str]:
            return (
                sa.select(column)
                .where(
                    states.c.document_id == documents.c.id,
                    states.c.index_version_id == versions.c.id,
                )
                .scalar_subquery()
            )

        # 실패한 문서를 고르는 조건은 한 번만 읽고 색인 상태는 한 줄씩 찾는다.
        # 실행 계획을 보니 데이터베이스가 그 조건에 걸리는 문서 10,000건을 1건으로
        # 어림했고(2026-12-29, 손으로 봤다), 고른 목록을 자기 자신과 잇거나 색인 상태
        # 표를 이어 붙인 질의는 문서마다 상대를 처음부터 읽었다.
        seen = (
            sa.select(
                documents.c.id.label("document_id"),
                documents.c.status.label("document_status"),
                documents.c.error_code.label("document_error_code"),
                versions.c.id.label("version_id"),
                knowledge_bases.c.name.label("knowledge_base"),
                state_of(states.c.status).label("state"),
                state_of(states.c.error_code).label("error_code"),
                has_chunks.label("has_chunks"),
                missed_by_model.label("by_model"),
            )
            .select_from(
                documents.outerjoin(visible_versions, members.c.group_id == documents.c.group_id)
            )
            .where(overall_status_condition(OverallStatus.FAILED))
            .subquery()
        )
        unknown = ErrorCode.INTERNAL_ERROR.value
        # 문서 하나의 조회는 지식베이스 이름의 코드 포인트 순으로 처음 만난 실패의 코드를 낸다.
        first_failure = sa.type_coerce(
            sa.func.array_agg(
                aggregate_order_by(
                    sa.func.coalesce(seen.c.error_code, unknown),
                    seen.c.knowledge_base.collate("C"),
                )
            ).filter(seen.c.state == IndexStateStatus.FAILED.value),
            ARRAY(sa.Text),
        )
        error_code = sa.case(
            (
                seen.c.document_status == DocumentStatus.FAILED.value,
                sa.func.coalesce(seen.c.document_error_code, unknown),
            ),
            else_=sa.func.coalesce(first_failure[1], unknown),
        )
        visible = sa.func.count(seen.c.version_id)
        without_chunks = sa.and_(seen.c.version_id.is_not(None), ~seen.c.has_chunks)
        searchable = sa.and_(visible > 0, sa.not_(sa.func.bool_or(without_chunks)))
        by_model = sa.and_(
            sa.func.bool_or(without_chunks),
            sa.not_(sa.func.bool_or(sa.and_(without_chunks, ~seen.c.by_model))),
        )
        per_document = (
            sa.select(
                error_code.label("error_code"),
                searchable.label("searchable"),
                by_model.label("by_model"),
            )
            .group_by(seen.c.document_id, seen.c.document_status, seen.c.document_error_code)
            .subquery()
        )
        rows = await self._connection.execute(
            sa.select(
                per_document.c.error_code,
                per_document.c.searchable,
                per_document.c.by_model,
                sa.func.count(),
            ).group_by(
                per_document.c.error_code, per_document.c.searchable, per_document.c.by_model
            )
        )
        return [
            FailedDocumentTally(ErrorCode(row[0]), bool(row[1]), bool(row[2]), row[3])
            for row in rows
        ]

    async def has_searchable_chunks(self, index_version_id: UUID) -> bool:
        chunks = tables.chunks
        versions = tables.index_versions
        members = tables.knowledge_base_groups
        found = await self._connection.scalar(
            sa.select(
                sa.exists().where(
                    chunks.c.index_version_id == index_version_id,
                    versions.c.id == index_version_id,
                    members.c.knowledge_base_id == versions.c.knowledge_base_id,
                    members.c.group_id == chunks.c.group_id,
                )
            )
        )
        return bool(found)

    async def _share_versions(self, condition: sa.ColumnElement[bool]) -> None:
        """버전 행을 ID 순으로 함께 읽는 잠금으로 잡는다. 조각을 고치는 메서드는 조각 표를 쓰기 전에
        표시를 남길 버전 행을 이것으로 잡는다. 조각을 먼저 쓰고 버전 행을 기다리면, 버전 행을 잡은
        채 조각 표를 기다리는 일(조각을 옮기는 문서 삭제, 색인을 만드는 재색인 시작)과 서로를
        기다린다."""
        versions = tables.index_versions
        await self._connection.execute(
            sa.select(versions.c.id)
            .where(condition)
            .order_by(versions.c.id)
            .with_for_update(read=True)
        )

    async def _lock_chunk_versions(
        self, document_id: UUID, index_version_id: UUID | None = None
    ) -> None:
        """문서의 조각이 있는 버전 행을 잡는다. `index_version_id`를 주면 그 버전만 본다."""
        chunks = tables.chunks
        conditions = [chunks.c.document_id == document_id]
        if index_version_id is not None:
            conditions.append(chunks.c.index_version_id == index_version_id)
        await self._share_versions(
            tables.index_versions.c.id.in_(sa.select(chunks.c.index_version_id).where(*conditions))
        )

    async def archive_chunks(self, document_id: UUID, archived_at: datetime) -> None:
        # 삭제 보관함은 조각 표의 칸에 보관 시각만 더한 것이라 칸 이름이 같다.
        names = [column.name for column in tables.chunks.c]
        stamp = sa.cast(sa.literal(archived_at), tables.archived_chunks.c.archived_at.type)
        await self._lock_chunk_versions(document_id)
        await self._connection.execute(
            sa.insert(tables.archived_chunks).from_select(
                [*names, "archived_at"],
                sa.select(*(tables.chunks.c[name] for name in names), stamp).where(
                    tables.chunks.c.document_id == document_id
                ),
            )
        )
        await self.delete_chunks(document_id, None)

    async def restore_archived_chunks(
        self, document: Document, index_version_ids: Sequence[UUID]
    ) -> dict[UUID, int]:
        await self._share_versions(tables.index_versions.c.id.in_(index_version_ids))
        archived = tables.archived_chunks
        copies: dict[str, object] = {
            "group_id": document.group_id,
            "updated_at": document.updated_at,
            "effective_date": document.effective_date,
            "access_groups": list(document.access_groups),
        }
        names = [column.name for column in tables.chunks.c]
        # 복사 칸은 문서 행의 지금 값이다. 값이 비었을 수 있어 칸의 형으로 캐스트해야
        # `INSERT … SELECT`가 형을 정한다.
        selected = [
            sa.cast(sa.literal(copies[name]), tables.chunks.c[name].type)
            if name in copies
            else archived.c[name]
            for name in names
        ]
        result = await self._connection.execute(
            sa.insert(tables.chunks)
            .from_select(
                names,
                sa.select(*selected).where(
                    archived.c.document_id == document.id,
                    archived.c.index_version_id.in_(index_version_ids),
                    archived.c.source_content_hash == document.content_hash,
                ),
            )
            .returning(tables.chunks.c.index_version_id)
        )
        restored = dict(Counter(row[0] for row in result))
        await self._leave_marks((document.id, version_id) for version_id in restored)
        return restored

    async def delete_archived_chunks(self, document_id: UUID) -> None:
        await self._connection.execute(
            sa.delete(tables.archived_chunks).where(
                tables.archived_chunks.c.document_id == document_id
            )
        )

    async def count_chunks(self, document_id: UUID, index_version_id: UUID) -> int:
        chunks = tables.chunks
        count = await self._connection.scalar(
            sa.select(sa.func.count()).where(
                chunks.c.document_id == document_id, chunks.c.index_version_id == index_version_id
            )
        )
        return 0 if count is None else count

    async def summarize_chunks(self, document_id: UUID, index_version_id: UUID) -> ChunkSummary:
        chunks = tables.chunks
        row = (
            await self._connection.execute(
                sa.select(sa.func.count(), sa.func.bool_or(chunks.c.old_settings)).where(
                    chunks.c.document_id == document_id,
                    chunks.c.index_version_id == index_version_id,
                )
            )
        ).one()
        return ChunkSummary(count=row[0], old_settings=bool(row[1]))

    async def sum_chunks_by_group(
        self, index_version_id: UUID, group_ids: Sequence[UUID]
    ) -> dict[UUID, int]:
        states = tables.document_index_states
        documents = tables.documents
        rows = await self._connection.execute(
            sa.select(documents.c.group_id, sa.func.sum(states.c.chunk_count))
            .join(documents, documents.c.id == states.c.document_id)
            .where(
                states.c.index_version_id == index_version_id,
                documents.c.deleted_at.is_(None),
                ~of_deleted_source(),
                documents.c.group_id.in_(group_ids),
            )
            .group_by(documents.c.group_id)
            # 포트는 조각이 없는 그룹을 맵에서 뺀다고 정한다. 합이 0이면 담지 않는다.
            .having(sa.func.sum(states.c.chunk_count) > 0)
        )
        return {row[0]: int(row[1]) for row in rows}

    async def list_chunks(self, document_id: UUID, index_version_id: UUID) -> list[StoredChunk]:
        chunks = tables.chunks
        rows = (
            (
                await self._connection.execute(
                    sa.select(chunks)
                    .where(
                        chunks.c.document_id == document_id,
                        chunks.c.index_version_id == index_version_id,
                    )
                    .order_by(chunks.c.ordinal)
                )
            )
            .mappings()
            .all()
        )
        return [
            StoredChunk(
                ordinal=row["ordinal"],
                text=row["text"],
                token_count=row["token_count"],
                location=_location(row["location"]),
                embedding=tuple(float(value) for value in row["embedding"]),
                source_content_hash=row["source_content_hash"],
                old_settings=row["old_settings"],
            )
            for row in rows
        ]

    async def list_copy_chunks(self, document_id: UUID, index_version_id: UUID) -> list[CopyChunk]:
        chunks = tables.chunks
        rows = await self._connection.execute(
            sa.select(
                chunks.c.id,
                chunks.c.group_id,
                chunks.c.updated_at,
                chunks.c.embedding,
                _WORD_COUNTS.label("words"),
            )
            .where(
                chunks.c.document_id == document_id,
                chunks.c.index_version_id == index_version_id,
            )
            .order_by(chunks.c.ordinal)
        )
        return [
            CopyChunk(
                chunk_id=row.id,
                document_id=document_id,
                group_id=row.group_id,
                updated_at=row.updated_at,
                vector=tuple(float(value) for value in row.embedding),
                words=dict(row.words),
            )
            for row in rows
        ]

    async def list_copy_targets(self) -> list[CopyTarget]:
        versions = tables.index_versions
        copies = tables.search_copies
        rows = await self._connection.execute(
            sa.select(
                versions.c.id,
                versions.c.embedding_dimensions,
                copies.c.copy_id,
                copies.c.format_version,
                copies.c.collection_created_at,
                copies.c.filled_at,
            )
            .join_from(versions, copies, copies.c.index_version_id == versions.c.id, isouter=True)
            .where(
                versions.c.status.in_(
                    (IndexVersionStatus.BUILDING.value, IndexVersionStatus.CURRENT.value)
                )
            )
            .order_by(versions.c.id)
        )
        return [
            CopyTarget(
                index_version_id=row.id,
                dimensions=row.embedding_dimensions,
                copy_id=row.copy_id,
                format_version=row.format_version,
                collection_created_at=row.collection_created_at,
                filled_at=row.filled_at,
            )
            for row in rows
        ]

    async def list_copy_ids(self) -> frozenset[UUID]:
        rows = await self._connection.execute(sa.select(tables.search_copies.c.copy_id))
        return frozenset(rows.scalars())

    async def list_chunk_values(
        self, index_version_id: UUID, after: UUID | None, limit: int
    ) -> list[CopyChunkValues]:
        chunks = tables.chunks
        statement = (
            sa.select(chunks.c.id, chunks.c.document_id, chunks.c.group_id, chunks.c.updated_at)
            .where(chunks.c.index_version_id == index_version_id)
            .order_by(chunks.c.id)
            .limit(limit)
        )
        if after is not None:
            statement = statement.where(chunks.c.id > after)
        rows = await self._connection.execute(statement)
        return [
            CopyChunkValues(row.id, row.document_id, row.group_id, row.updated_at) for row in rows
        ]

    async def leave_drift_marks(
        self, index_version_id: UUID, document_ids: Collection[UUID]
    ) -> int:
        marks = tables.search_copy_marks
        marked = set(
            await self._connection.scalars(
                sa.select(marks.c.document_id).where(
                    marks.c.index_version_id == index_version_id,
                    marks.c.document_id.in_(document_ids),
                )
            )
        )
        await self._leave_marks((document_id, index_version_id) for document_id in document_ids)
        return len(set(document_ids) - marked)

    async def leave_marks_before_copy_insert(
        self, document_id: UUID, index_version_ids: Sequence[UUID]
    ) -> dict[UUID, int]:
        if not index_version_ids:
            return {}
        rows = await self._connection.execute(
            _LEAVE_INSERT_MARKS,
            {"document_id": document_id, "index_version_ids": list(index_version_ids)},
        )
        return {row.index_version_id: row.number for row in rows}

    async def count_words(self, keyword_texts: Sequence[str]) -> list[dict[str, int]]:
        if not keyword_texts:
            return []
        rows = await self._connection.execute(_COUNT_WORDS, {"keyword_texts": list(keyword_texts)})
        return [dict(row.words) for row in rows]

    async def get_mark_number(self, document_id: UUID, index_version_id: UUID) -> int | None:
        marks = tables.search_copy_marks
        return await self._connection.scalar(
            sa.select(marks.c.number).where(
                marks.c.document_id == document_id,
                marks.c.index_version_id == index_version_id,
            )
        )

    async def read_copy_report(self, index_version_id: UUID) -> CopyVersionReport:
        copies = tables.search_copies
        marks = tables.search_copy_marks
        chunks = tables.chunks
        row = (
            await self._connection.execute(
                sa.select(copies).where(copies.c.index_version_id == index_version_id)
            )
        ).one_or_none()
        filling = sa.select(marks.c.document_id).where(
            marks.c.index_version_id == index_version_id, marks.c.left_by_filling
        )
        counted = (
            await self._connection.execute(
                sa.select(
                    sa.func.count().label("chunks"),
                    sa.func.count().filter(chunks.c.document_id.in_(filling)).label("unfilled"),
                )
                .select_from(chunks)
                .where(chunks.c.index_version_id == index_version_id)
            )
        ).one()
        oldest: datetime | None = await self._connection.scalar(
            sa.select(sa.func.min(marks.c.first_marked_at)).where(
                marks.c.index_version_id == index_version_id
            )
        )
        rejection: str | None = None if row is None else row.rejection_code
        return CopyVersionReport(
            format_version=None if row is None else row.format_version,
            fill_started_at=None if row is None else row.fill_started_at,
            collection_created_at=None if row is None else row.collection_created_at,
            filled_at=None if row is None else row.filled_at,
            rejection=None if rejection is None else CopyFailureReason(rejection),
            chunk_count=counted.chunks,
            unfilled_chunk_count=counted.unfilled,
            marks=await self.count_copy_marks(index_version_id),
            oldest_marked_at=oldest,
        )

    async def count_copy_marks(self, index_version_id: UUID) -> dict[CopyFailureReason | None, int]:
        marks = tables.search_copy_marks
        rows = await self._connection.execute(
            sa.select(marks.c.failure_code, sa.func.count().label("documents"))
            .where(marks.c.index_version_id == index_version_id)
            .group_by(marks.c.failure_code)
        )
        return {
            None if row.failure_code is None else CopyFailureReason(row.failure_code): row.documents
            for row in rows
        }

    async def _lock_search_copy(self, index_version_id: UUID) -> UUID | None:
        """버전의 사본 상태 줄을 고치는 잠금(`FOR NO KEY UPDATE`)으로 잡고 사본의 UUID를 낸다. 줄이
        없으면 `None`이다."""
        copies = tables.search_copies
        return await self._connection.scalar(
            sa.select(copies.c.copy_id)
            .where(copies.c.index_version_id == index_version_id)
            .with_for_update(key_share=True)
        )

    async def try_start_copy_fill(
        self, index_version_id: UUID, copy_id: UUID, now: datetime, *, replaces: UUID | None
    ) -> int | None:
        if await self._lock_search_copy(index_version_id) != replaces:
            return None
        row = {
            "copy_id": copy_id,
            "format_version": SEARCH_COPY_FORMAT_VERSION,
            "fill_started_at": now,
            "collection_created_at": None,
            "filled_at": None,
            "rejection_code": None,
            "rejected_at": None,
        }
        await self._connection.execute(
            insert(tables.search_copies)
            .values(index_version_id=index_version_id, **row)
            .on_conflict_do_update(
                index_elements=[tables.search_copies.c.index_version_id], set_=row
            )
        )
        marked = await self._connection.execute(
            _LEAVE_FILL_MARKS, {"index_version_id": index_version_id, "now": now}
        )
        return marked.rowcount

    async def record_collection_created(
        self, index_version_id: UUID, copy_id: UUID, now: datetime
    ) -> bool:
        if await self._lock_search_copy(index_version_id) != copy_id:
            return False
        copies = tables.search_copies
        await self._connection.execute(
            sa.update(copies)
            .where(copies.c.index_version_id == index_version_id)
            .values(
                collection_created_at=sa.func.coalesce(copies.c.collection_created_at, now),
                rejection_code=None,
                rejected_at=None,
            )
        )
        return True

    async def record_collection_failure(
        self, index_version_id: UUID, copy_id: UUID, reason: CopyFailureReason, now: datetime
    ) -> bool:
        if await self._lock_search_copy(index_version_id) != copy_id:
            return False
        copies = tables.search_copies
        # 다른 작업자가 이미 만든 컬렉션이면 늦게 온 실패를 적지 않는다. 적으면 지울 자리가 없다.
        updated = await self._connection.execute(
            sa.update(copies)
            .where(
                copies.c.index_version_id == index_version_id,
                copies.c.collection_created_at.is_(None),
            )
            .values(rejection_code=reason.value, rejected_at=now)
        )
        return updated.rowcount > 0

    async def list_marked_documents(self, retry_before: datetime, limit: int) -> list[UUID]:
        rows = await self._connection.execute(
            _LIST_MARKED_DOCUMENTS,
            {
                "format_version": SEARCH_COPY_FORMAT_VERSION,
                "own_reasons": _OWN_REASONS,
                "retry_before": retry_before,
                "limit": limit,
            },
        )
        return list(rows.scalars())

    async def list_reflectable_marks(
        self, document_id: UUID, retry_before: datetime
    ) -> list[CopyMark]:
        rows = await self._connection.execute(
            _LIST_REFLECTABLE_MARKS,
            {
                "format_version": SEARCH_COPY_FORMAT_VERSION,
                "own_reasons": _OWN_REASONS,
                "retry_before": retry_before,
                "document_id": document_id,
            },
        )
        return [
            CopyMark(
                document_id=document_id,
                index_version_id=row.index_version_id,
                copy_id=row.copy_id,
                number=row.number,
            )
            for row in rows
        ]

    async def list_document_marks(
        self, document_ids: Collection[UUID]
    ) -> dict[UUID, list[DocumentCopyMark]]:
        marks = tables.search_copy_marks
        rows = await self._connection.execute(
            sa.select(
                marks.c.document_id,
                marks.c.index_version_id,
                marks.c.left_by_chunk_change,
                marks.c.failure_code,
                marks.c.failed_at,
            ).where(marks.c.document_id.in_(document_ids))
        )
        found: dict[UUID, list[DocumentCopyMark]] = {}
        for row in rows:
            found.setdefault(row.document_id, []).append(
                DocumentCopyMark(
                    index_version_id=row.index_version_id,
                    left_by_chunk_change=row.left_by_chunk_change,
                    failure_reason=None
                    if row.failure_code is None
                    else CopyFailureReason(row.failure_code),
                    changed_since_failure=row.failure_code is not None and row.failed_at is None,
                )
            )
        return found

    async def delete_mark(self, mark: CopyMark, written: Collection[tuple[UUID, datetime]]) -> bool:
        if await self._lock_search_copy(mark.index_version_id) != mark.copy_id:
            return False
        deleted = await self._connection.execute(
            _DELETE_MARK,
            {
                "document_id": mark.document_id,
                "index_version_id": mark.index_version_id,
                "number": mark.number,
                "group_ids": [group_id for group_id, _ in written],
                "updated_ats": [updated_at for _, updated_at in written],
            },
        )
        return deleted.first() is not None

    async def record_mark_failure(
        self, mark: CopyMark, reason: CopyFailureReason, now: datetime
    ) -> bool:
        if await self._lock_search_copy(mark.index_version_id) != mark.copy_id:
            return False
        marks = tables.search_copy_marks
        failed_at: datetime | sa.Case[datetime | None] = now
        if reason in DOCUMENT_COPY_REASONS:
            # 번호가 새것이면 번호를 읽은 뒤에 조각이 바뀌었다. 거절당한 것이 지금 내용이 아닐 수
            # 있어 `_LEAVE_MARKS`처럼 적은 때를 비운다.
            failed_at = sa.case((marks.c.number == mark.number, now), else_=sa.null())
        await self._connection.execute(
            sa.update(marks)
            .where(
                marks.c.document_id == mark.document_id,
                marks.c.index_version_id == mark.index_version_id,
            )
            .values(failure_code=reason.value, failed_at=failed_at)
        )
        return True

    async def record_failure_on_all_marks(self, reason: CopyFailureReason, now: datetime) -> None:
        await self._connection.execute(
            _FAIL_ALL_MARKS, {"reason": reason.value, "now": now, "own_reasons": _OWN_REASONS}
        )

    async def clear_mark_failures(self, reasons: Collection[CopyFailureReason]) -> None:
        await self._connection.execute(
            _CLEAR_MARK_FAILURES, {"reasons": sorted(reason.value for reason in reasons)}
        )

    async def is_copy_ready_to_switch(self, index_version_id: UUID) -> bool:
        ready = await self._connection.scalar(
            _COPY_CAUGHT_UP,
            {
                "index_version_id": index_version_id,
                "format_version": SEARCH_COPY_FORMAT_VERSION,
                "invalid": CopyFailureReason.INVALID.value,
            },
        )
        return ready is True

    async def try_mark_copy_filled(self, index_version_id: UUID, now: datetime) -> datetime | None:
        # 표시를 지우는 작업 단위는 이 줄을 이미 잠갔다. 잠그지 않고 온 1분마다의 검사가 그 작업
        # 단위를 기다려, 지우는 중인 표시를 남은 것으로 보지 않게 한다.
        await self._lock_search_copy(index_version_id)
        result = await self._connection.execute(
            _MARK_COPY_FILLED,
            {
                "index_version_id": index_version_id,
                "now": now,
                "invalid": CopyFailureReason.INVALID.value,
            },
        )
        return result.scalar_one_or_none()

    async def list_chunk_page(
        self, document_id: UUID, index_version_id: UUID, after: int | None, limit: int
    ) -> list[ChunkListing]:
        chunks = tables.chunks
        conditions = [
            chunks.c.document_id == document_id,
            chunks.c.index_version_id == index_version_id,
        ]
        if after is not None:
            conditions.append(chunks.c.ordinal > after)
        rows = (
            (
                await self._connection.execute(
                    sa.select(
                        chunks.c.id,
                        chunks.c.ordinal,
                        chunks.c.text,
                        chunks.c.token_count,
                        chunks.c.location,
                    )
                    .where(*conditions)
                    .order_by(chunks.c.ordinal)
                    .limit(limit)
                )
            )
            .mappings()
            .all()
        )
        return [
            ChunkListing(
                id=row["id"],
                ordinal=row["ordinal"],
                text=row["text"],
                token_count=row["token_count"],
                location=_location(row["location"]),
            )
            for row in rows
        ]

    async def count_states(self, index_version_id: UUID) -> dict[IndexStateStatus, int]:
        states = tables.document_index_states
        rows = await self._connection.execute(
            sa.select(states.c.status, sa.func.count())
            .where(states.c.index_version_id == index_version_id)
            .group_by(states.c.status)
        )
        return {IndexStateStatus(status): count for status, count in rows}

    async def count_progress_states(self, index_version_id: UUID) -> dict[IndexStateStatus, int]:
        # 상태와 표시를 한 문장으로 읽는다. 나눠 읽으면 그 사이에 끝난 색인이 두 번 세인다.
        states = tables.document_index_states
        marks = tables.search_copy_marks
        unreflected = sa.and_(
            states.c.status == IndexStateStatus.INDEXED.value,
            sa.exists().where(
                marks.c.document_id == states.c.document_id,
                marks.c.index_version_id == states.c.index_version_id,
            ),
        )
        counted = sa.case(
            (unreflected, IndexStateStatus.PENDING.value), else_=states.c.status
        ).label("counted")
        rows = await self._connection.execute(
            sa.select(counted, sa.func.count())
            .where(states.c.index_version_id == index_version_id)
            .group_by(sa.literal_column("counted"))
        )
        return {IndexStateStatus(status): count for status, count in rows}

    async def create_pending_states(
        self, index_version_id: UUID, document_ids: Sequence[UUID], now: datetime
    ) -> None:
        if not document_ids:
            return
        await self._connection.execute(
            insert(tables.document_index_states),
            [
                {
                    "document_id": document_id,
                    "index_version_id": index_version_id,
                    "status": IndexStateStatus.PENDING.value,
                    "chunk_count": 0,
                    "built_content_hash": None,
                    "error_code": None,
                    "updated_at": now,
                }
                for document_id in document_ids
            ],
        )

    async def get_state(self, document_id: UUID, index_version_id: UUID) -> IndexState | None:
        states = tables.document_index_states
        row = (
            (
                await self._connection.execute(
                    sa.select(states).where(
                        states.c.document_id == document_id,
                        states.c.index_version_id == index_version_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        error_code: str | None = row["error_code"]
        return IndexState(
            document_id=row["document_id"],
            index_version_id=row["index_version_id"],
            status=IndexStateStatus(row["status"]),
            chunk_count=row["chunk_count"],
            built_content_hash=row["built_content_hash"],
            error_code=None if error_code is None else ErrorCode(error_code),
            updated_at=row["updated_at"],
        )

    async def save_state(self, state: IndexState) -> None:
        values = {
            "status": state.status.value,
            "chunk_count": state.chunk_count,
            "built_content_hash": state.built_content_hash,
            "error_code": None if state.error_code is None else state.error_code.value,
            "updated_at": state.updated_at,
        }
        insertion = insert(tables.document_index_states).values(
            document_id=state.document_id, index_version_id=state.index_version_id, **values
        )
        await self._connection.execute(
            insertion.on_conflict_do_update(
                index_elements=["document_id", "index_version_id"], set_=values
            )
        )

    async def copy_failures(self, from_version_id: UUID, to_version_id: UUID) -> None:
        states = tables.document_index_states
        chunks = tables.chunks
        failed = states.alias("failed")
        chunk_count = (
            sa.select(sa.func.count())
            .where(
                chunks.c.document_id == failed.c.document_id,
                chunks.c.index_version_id == to_version_id,
            )
            .scalar_subquery()
        )
        columns = {
            "document_id": failed.c.document_id,
            "index_version_id": sa.cast(sa.literal(to_version_id), states.c.index_version_id.type),
            "status": sa.literal(IndexStateStatus.FAILED.value),
            "chunk_count": chunk_count,
            "built_content_hash": sa.cast(sa.null(), states.c.built_content_hash.type),
            "error_code": failed.c.error_code,
            "updated_at": failed.c.updated_at,
        }
        insertion = insert(states).from_select(
            list(columns),
            sa.select(*columns.values()).where(
                failed.c.index_version_id == from_version_id,
                failed.c.status == IndexStateStatus.FAILED.value,
            ),
            include_defaults=False,
        )
        await self._connection.execute(
            insertion.on_conflict_do_update(
                index_elements=["document_id", "index_version_id"],
                set_={
                    name: insertion.excluded[name]
                    for name in columns
                    if name not in ("document_id", "index_version_id")
                },
                where=states.c.status == IndexStateStatus.PENDING.value,
            )
        )

    async def delete_state(self, document_id: UUID, index_version_id: UUID) -> None:
        states = tables.document_index_states
        await self._connection.execute(
            sa.delete(states).where(
                states.c.document_id == document_id, states.c.index_version_id == index_version_id
            )
        )

    async def list_pending_versions(self, document_id: UUID) -> list[IndexVersion]:
        states = tables.document_index_states
        versions = tables.index_versions
        result = await self._connection.execute(
            sa.select(versions)
            .join(states, states.c.index_version_id == versions.c.id)
            .where(
                states.c.document_id == document_id,
                states.c.status == IndexStateStatus.PENDING.value,
                versions.c.status == IndexVersionStatus.BUILDING.value,
            )
            .order_by(versions.c.id)
        )
        return [index_version_of(row) for row in result.mappings()]

    async def delete_states(
        self, document_id: UUID, *, keep_pending_outside: Collection[UUID] | None = None
    ) -> None:
        states = tables.document_index_states
        versions = tables.index_versions
        targeted = [states.c.document_id == document_id]
        if keep_pending_outside is not None:
            unheld = sa.select(versions.c.id).where(
                versions.c.status == IndexVersionStatus.BUILDING.value,
                versions.c.knowledge_base_id.not_in(keep_pending_outside),
            )
            targeted.append(
                sa.not_(
                    sa.and_(
                        states.c.status == IndexStateStatus.PENDING.value,
                        states.c.index_version_id.in_(unheld),
                    )
                )
            )
        await self._connection.execute(sa.delete(states).where(*targeted))

    async def delete_states_of_version(self, index_version_id: UUID) -> None:
        states = tables.document_index_states
        await self._connection.execute(
            sa.delete(states).where(states.c.index_version_id == index_version_id)
        )

    async def delete_states_of_group(self, index_version_id: UUID, group_id: UUID) -> None:
        states = tables.document_index_states
        of_group = sa.select(tables.documents.c.id).where(tables.documents.c.group_id == group_id)
        await self._connection.execute(
            sa.delete(states).where(
                states.c.index_version_id == index_version_id, states.c.document_id.in_(of_group)
            )
        )

    async def _set_local(self, name: str, value: str) -> None:
        await self._connection.execute(sa.select(sa.func.set_config(name, value, sa.true())))

    async def _apply_search_settings(self, query: SearchQuery) -> None:
        """검색 문장과 진단 문장이 함께 거는 HNSW 설정. 트랜잭션 안에서만 바꾼다."""
        # `hnsw.ef_search`의 기본 40은 후보 50개를 채우지 못한다(명세 "검색 흐름").
        await self._set_local("hnsw.ef_search", str(query.candidates))
        if query.filter.is_active:
            # 필터가 좁으면 색인 스캔이 후보 수를 채우기 전에 끝난다. 반복 스캔이 더 읽게 한다.
            await self._set_local("hnsw.iterative_scan", "relaxed_order")

    @asynccontextmanager
    async def _scan_plan(self, scan: CandidateScan) -> AsyncGenerator[None]:
        """`EXACT`이면 몸통이 도는 동안 색인 스캔을 꺼 HNSW 색인을 쓰지 않는 계획을 고르게 한다.
        `SET LOCAL`은 트랜잭션이 끝날 때까지 남으므로 몸통이 끝나면 끄기 전 값으로 되돌려, 같은
        트랜잭션에서 뒤에 부른 검색이 HNSW 계획을 쓰게 한다. 몸통에서 데이터베이스 오류가 나면
        트랜잭션이 어차피 되돌려지므로 되돌리지 않고 오류를 그대로 올린다."""
        if scan is CandidateScan.INDEX:
            yield
            return
        previous = str(
            await self._connection.scalar(sa.select(sa.func.current_setting("enable_indexscan")))
        )
        await self._set_local("enable_indexscan", "off")
        yield
        await self._set_local("enable_indexscan", previous)

    async def list_confirmed_chunks(self, check: ChunkCheck) -> ConfirmedChunks:
        result = await self._connection.execute(
            sa.text(_confirm_sql(check.filter)), _confirm_parameters(check)
        )
        rows = result.mappings().all()
        is_current: bool = rows[0]["is_current"] is True
        chunks = tuple(self._confirmed_chunk(row) for row in rows if row["id"] is not None)
        return ConfirmedChunks(is_current=is_current, chunks=chunks)

    async def explain_confirmed_chunks(self, check: ChunkCheck) -> str:
        """확인하는 문장의 계획을 글로 낸다. 시험이 조각을 기본 키로만 찾는지 본다."""
        rows = await self._connection.execute(
            sa.text("EXPLAIN " + _confirm_sql(check.filter)), _confirm_parameters(check)
        )
        return "\n".join(row[0] for row in rows)

    async def explain_confirmed_chunks_generic(self, check: ChunkCheck) -> str:
        """위와 같되 매개변수를 모르는 일반 계획이다. 필터 없는 확인만 받는다."""
        statement = _confirm_sql(check.filter)
        for position, name in enumerate(("version", "knowledge_base", "chunk_ids"), start=1):
            statement = re.sub(rf"(?<!:):{name}\b", f"${position}", statement)
        await self._connection.execute(sa.text("SET LOCAL plan_cache_mode = force_generic_plan"))
        await self._connection.execute(
            sa.text(f"PREPARE explain_confirm(uuid, uuid, uuid[]) AS {statement}")
        )
        ids = "{" + ",".join(str(chunk_id) for chunk_id in check.chunk_ids) + "}"
        arguments = ", ".join(
            _sql_literal(str(value))
            for value in (check.index_version_id, check.knowledge_base_id, ids)
        )
        rows = await self._connection.execute(
            sa.text(f"EXPLAIN EXECUTE explain_confirm({arguments})")
        )
        return "\n".join(row[0] for row in rows)

    async def split_query_words(self, keywords: Sequence[str]) -> list[str]:
        words = await self._connection.scalar(
            sa.select(sa.func.tsvector_to_array(_keyword_vector(" ".join(keywords))))
        )
        return [str(word) for word in words or ()]

    async def list_copy_failure_reasons(
        self, index_version_id: UUID | None
    ) -> list[CopyFailureReason]:
        copies = tables.search_copies
        marks = tables.search_copy_marks
        versions = tables.index_versions
        # 물러난 버전의 사본 줄은 남아 있을 수 있으므로, 살아 있는 버전의 것만 읽는다.
        alive = sa.select(versions.c.id).where(
            versions.c.status.in_(
                (IndexVersionStatus.BUILDING.value, IndexVersionStatus.CURRENT.value)
            )
        )
        rejected = sa.select(copies.c.rejection_code.label("reason")).where(
            copies.c.rejection_code.is_not(None), copies.c.index_version_id.in_(alive)
        )
        failed = sa.select(marks.c.failure_code.label("reason")).where(
            marks.c.failure_code.is_not(None), marks.c.index_version_id.in_(alive)
        )
        if index_version_id is not None:
            rejected = rejected.where(copies.c.index_version_id == index_version_id)
            failed = failed.where(marks.c.index_version_id == index_version_id)
        rows = await self._connection.execute(sa.union(rejected, failed))
        return [CopyFailureReason(row.reason) for row in rows]

    async def search_candidates(self, query: SearchQuery) -> SearchCandidates:
        await self._apply_search_settings(query)
        result = await self._connection.execute(
            sa.text(search_sql(query)), _search_parameters(query)
        )
        rows = result.mappings().all()
        is_current: bool = rows[0]["is_current"] is True
        hits = tuple(self._hit(row) for row in rows if row["id"] is not None)
        return SearchCandidates(is_current=is_current, hits=hits)

    async def diagnose_candidates(
        self, query: SearchQuery, *, scan: CandidateScan
    ) -> SearchDiagnosis:
        await self._apply_search_settings(query)
        async with self._scan_plan(scan):
            result = await self._connection.execute(
                sa.text(diagnosis_sql(query, scan)), _search_parameters(query)
            )
            rows = result.mappings().all()
        is_current: bool = rows[0]["is_current"] is True
        lines = tuple(self._diagnosed_hit(row) for row in rows if row["id"] is not None)
        return SearchDiagnosis(is_current=is_current, hits=lines)

    async def explain_diagnosis(self, query: SearchQuery, *, scan: CandidateScan) -> str:
        """진단 문장의 계획을 글로 낸다. 시험이 `scan`마다 버전의 HNSW 부분 색인을 쓰는지 본다.
        `INDEX`는 작은 표에서도 색인을 고르게 `explain_search`처럼 순차 스캔을 끄고 트랜잭션이
        끝날 때까지 그대로 둔다. `EXACT`는 실제 호출과 같은 설정으로 계획을 보려고 순차 스캔을
        끄지 않는다. 그래서 `INDEX`의 계획을 본 뒤 같은 트랜잭션에서 `EXACT`의 계획을 보면 안
        된다."""
        if scan is CandidateScan.INDEX:
            await self._connection.execute(sa.text("SET LOCAL enable_seqscan = off"))
        async with self._scan_plan(scan):
            rows = await self._connection.execute(
                sa.text("EXPLAIN " + diagnosis_sql(query, scan)), _search_parameters(query)
            )
            plan = "\n".join(row[0] for row in rows)
        return plan

    async def explain_search(self, query: SearchQuery) -> str:
        """검색 문장의 계획을 글로 낸다. 시험이 버전의 HNSW 부분 색인을 쓰는지 본다. 작은 표에서도
        색인을 고르게 순차 스캔을 끈다."""
        await self._connection.execute(sa.text("SET LOCAL enable_seqscan = off"))
        rows = await self._connection.execute(
            sa.text("EXPLAIN " + search_sql(query)), _search_parameters(query)
        )
        return "\n".join(row[0] for row in rows)

    async def explain_search_generic(self, query: SearchQuery) -> str:
        """`explain_search`와 같되 매개변수를 모르는 일반 계획이다. 같은 문장을 다섯 번 넘게 돌려
        서버가 준비시킨 뒤에 고르는 계획이 이것이다."""
        await self._connection.execute(sa.text("SET LOCAL enable_seqscan = off"))
        parameters = _search_parameters(query)
        types = {"vector": "text", "candidates": "int", "keywords": "text"}
        statement = search_sql(query)
        for position, name in enumerate(parameters, start=1):
            statement = re.sub(rf"(?<!:):{name}\b", f"${position}", statement)
        await self._connection.execute(sa.text("SET LOCAL plan_cache_mode = force_generic_plan"))
        declared = ", ".join(types[name] for name in parameters)
        await self._connection.execute(
            sa.text(f"PREPARE explain_search({declared}) AS {statement}")
        )
        arguments = ", ".join(_sql_literal(value) for value in parameters.values())
        rows = await self._connection.execute(
            sa.text(f"EXPLAIN EXECUTE explain_search({arguments})")
        )
        return "\n".join(row[0] for row in rows)

    @classmethod
    def _diagnosed_hit(cls, row: sa.RowMapping) -> DiagnosedHit:
        return DiagnosedHit(
            hit=cls._hit(row),
            ordinal=row["ordinal"],
            vector_rank=row["vector_rank"],
            keyword_rank=row["keyword_rank"],
            fused_rank=row["fused_rank"],
            vector_score=row["vector_score"],
            keyword_score=row["keyword_score"],
        )

    @staticmethod
    def _confirmed_chunk(row: sa.RowMapping) -> ConfirmedChunk:
        return ConfirmedChunk(
            chunk_id=row["id"],
            document_id=row["document_id"],
            source=row["source"],
            key=row["key"],
            title=row["title"],
            text=row["text"],
            location=_location(row["location"]),
            updated_at=row["updated_at"],
            effective_date=row["effective_date"],
            access_groups=tuple(row["access_groups"]),
            metadata=row["metadata"],
            group_id=row["group_id"],
            group=row["group_name"],
            ordinal=row["ordinal"],
        )

    @staticmethod
    def _hit(row: sa.RowMapping) -> SearchHit:
        return SearchHit(
            chunk_id=row["id"],
            document_id=row["document_id"],
            source=row["source"],
            key=row["key"],
            title=row["title"],
            text=row["text"],
            location=_location(row["location"]),
            updated_at=row["updated_at"],
            effective_date=row["effective_date"],
            access_groups=tuple(row["access_groups"]),
            metadata=row["metadata"],
            group_id=row["group_id"],
            group=row["group_name"],
            rrf_score=row["score"],
        )
