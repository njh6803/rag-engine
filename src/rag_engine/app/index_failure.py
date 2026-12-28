"""문서가 한 색인 버전에 실패했다고 적는 자리(명세 "수집 파이프라인과 작업", qdrant-search 명세
"재색인의 새 규칙").

파일 읽기의 실패, 파싱의 영구 실패, 임베딩의 영구 실패, 재시도 소진이 모두 `mark_version_failed`를
지난다. 그 (문서, 버전)에 하는 일은 차례로 셋이다.

1. 지금 내용의 것이 아닌 조각을 지운다. 두면 원천에 없는 글을 답의 근거로 낸다(원칙 VI). 원천의
   파일이 바뀌었거나 없어진 실패(`source_changed`)는 내용 해시가 같아도 모두 지운다.
2. 만드는 중인 버전이고 남은 조각이 없으면, 같은 지식베이스의 현재 버전이 같은 임베딩 모델과 차원일
   때 그 버전에 있는 지금 내용의 조각을 옛 설정의 조각으로 옮겨 담는다. 임베딩 서버를 부르지 않는다.
   `source_changed`로 실패한 문서는 옮기지 않는다.
3. 색인 상태를 `failed`와 남은 조각 수, 그 오류 코드로 쓴다.

만드는 중인 버전의 전환 검사(`check_building_switches`)는 부르는 쪽이 그 작업 단위에서 쓸 것을 모두
쓴 뒤에 부른다. 버전 하나를 쓸 때마다 부르면, 다른 버전에 아직 새 조각을 쓰기 전에 버전이 바뀌거나
물러난다. 모두 부르는 쪽이 문서 행을 잠근 작업 단위 안에서 부르고, 세대 대조는 부르는 쪽이 한다.

`drop_stale_results`는 실패를 새로 적지 않고 지금 내용의 것이 아닌 것만 치우는 자리다(새 조각을
만들지 않는 현재 버전, 이미 실패로 적힌 버전에서 다시 난 재시도 소진).
"""

from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime

from rag_engine.app.version_switch import check_version_switch
from rag_engine.domain.entities import (
    Document,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.ports import Transaction


async def mark_version_failed(
    transaction: Transaction,
    document: Document,
    version: IndexVersion,
    code: ErrorCode,
    now: datetime,
) -> None:
    source_changed = code is ErrorCode.SOURCE_CHANGED
    if source_changed:
        await transaction.index.delete_chunks(document.id, version.id)
    else:
        await transaction.index.delete_stale_chunks(document.id, version.id, document.content_hash)
    chunk_count = await transaction.index.count_chunks(document.id, version.id)
    if chunk_count == 0 and not source_changed and version.status is IndexVersionStatus.BUILDING:
        await _carry_over(transaction, document, version)
        chunk_count = await transaction.index.count_chunks(document.id, version.id)
    await transaction.index.save_state(
        IndexState(
            document_id=document.id,
            index_version_id=version.id,
            status=IndexStateStatus.FAILED,
            chunk_count=chunk_count,
            built_content_hash=None,
            error_code=code,
            updated_at=now,
        )
    )


async def check_building_switches(
    transaction: Transaction, versions: Iterable[IndexVersion]
) -> None:
    """실패를 적은 버전 가운데 만드는 중인 버전마다 전환 검사를 부른다."""
    for version in versions:
        if version.status is IndexVersionStatus.BUILDING:
            await check_version_switch(transaction, version)


async def drop_stale_results(
    transaction: Transaction, document: Document, version: IndexVersion
) -> None:
    """그 버전에서 문서의 지금 내용의 것이 아닌 조각과 성공 상태를 지운다. 지금 내용의 조각은 원천과
    어긋나지 않아 남긴다. 실패 상태는 지우지 않고(지우면 문서의 실패 표시가 까닭 없이 사라진다) 남은
    조각 수가 달라졌을 때 그 수만 고친다. 앞에 적힌 오류 코드와 때는 그대로다. `pending`의 수를
    바꾸지 않아 전환 검사를 새로 부를 일이 없다."""
    await transaction.index.delete_stale_chunks(document.id, version.id, document.content_hash)
    state = await transaction.index.get_state(document.id, version.id)
    if state is None:
        return
    if (
        state.status is IndexStateStatus.INDEXED
        and state.built_content_hash != document.content_hash
    ):
        await transaction.index.delete_state(document.id, version.id)
    elif state.status is IndexStateStatus.FAILED:
        remaining = await transaction.index.count_chunks(document.id, version.id)
        if remaining != state.chunk_count:
            await transaction.index.save_state(replace(state, chunk_count=remaining))


async def _carry_over(transaction: Transaction, document: Document, building: IndexVersion) -> None:
    """현재 버전의 지금 내용의 조각을 만드는 중인 버전에 옮겨 담는다. 임베딩 모델이나 차원이 다르면
    벡터를 쓸 수 없어 옮기지 않는다."""
    if building.knowledge_base_id is None:
        return
    for current in await transaction.catalog.list_live_index_versions(building.knowledge_base_id):
        if (
            current.status is IndexVersionStatus.CURRENT
            and current.embedding_model == building.embedding_model
            and current.embedding_dimensions == building.embedding_dimensions
        ):
            await transaction.index.copy_chunks_as_old_settings(
                document.id, current.id, building.id, document.content_hash
            )
            return
