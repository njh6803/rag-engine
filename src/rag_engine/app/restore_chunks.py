"""내용이 같은 복구(명세 "삭제, 되살림, 묘비", source-sync 명세 "문서 되살리기", "원천 삭제와
되살리기")가 조각을 되돌리는 단계. 수집 API의 같은 키 복구(`ingest`), 관리 API의 문서 복구
(`restore_document`), 원천 복구 작업(`restore_source`)이 함께 쓴다.

부르는 쪽이 문서 행을 먼저 잠그고(원천이 걸린 길이면 그 앞에 원천 행을 공유 잠금으로 잡는다), 복구할
문서(`deleted_at`을 비우고 세대와 수정 시각을 올린 것)를 준다. 이 단계가 지식베이스 행을
`FOR SHARE`로 잠그고 잠근 뒤에 소속과 살아 있는 버전을 다시 읽은 다음(`lock_targets`) 문서 행을
쓴다. 잠금 순서는 원천 행, 문서 행, 지식베이스 행, 작업 행이다. 원천 복구 작업은 묶음의
지식베이스 행을 조각을 고치기 전에 한꺼번에 잠그고 그것을 `held`로 준다. 그 뒤에 그룹이 새로 든
지식베이스는 잠그지 않고 문서의 색인 작업에 맡긴다.
`restore_locked_document`는 이미 잠근 지운 문서를 문서 행의 그룹과 내용 그대로 복구하는 겉껍질이다.
"""

from collections.abc import Collection
from dataclasses import replace
from datetime import datetime
from uuid import UUID

from rag_engine.app.live_versions import live_index_versions, unservable_current_ids
from rag_engine.app.lock_targets import Exclusive, follow_up, lock_targets
from rag_engine.domain.entities import (
    Document,
    DocumentStatus,
    IndexState,
    IndexStateStatus,
    IndexVersion,
    IndexVersionStatus,
)
from rag_engine.domain.ports import Transaction


async def restore_chunks(
    transaction: Transaction,
    document: Document,
    request_id: UUID,
    now: datetime,
    *,
    held: Collection[UUID] | None = None,
) -> UUID | None:
    """대상 버전은 이 단계가 지식베이스 행을 잠근 뒤에 다시 읽은 소속의 살아 있는 버전이다. 잠그기
    전에 읽은 뒤에 그룹을 뺀 지식베이스의 버전은 대상이 아니고, 그룹이 새로 든 지식베이스의 버전은
    잠기지 않았으므로 쓰지 않고 이 문서의 작업을 넣어 그 작업이 채우게 한다. 만든 내용 해시가 같은
    보관 조각을 대상 버전의 검색 표로 되돌리고 그 버전에 `indexed`를 쓴다. 보관 조각은 되돌렸든
    아니든 모두 지운다. 되돌릴 조각이 없는 대상 버전이 있으면 작업을 넣고, 그 버전이 만드는 중인
    버전이 아니면 `pending`을 쓴다(만드는 중인 버전에 `pending`을 쓰면 그 문서의 작업이 끝날 때까지
    버전이 전환되지 않을 수 있다. 명세 "재색인 시작" 항목). 만드는 중인 버전에 `indexed`를 써도 전환
    검사를 부르지 않는다. 그 버전에 색인 상태가 없던 문서의 `indexed` 한 행은 전환 검사의 첫
    조건(모든 색인 상태가 `indexed`나 `failed`)을 새로 채우지 못하고, 검사는 지식베이스 행을
    `FOR UPDATE`로 올려 잠가야 해서 같은 지식베이스의 복구끼리 서로를 기다릴 수 있다. 조각이
    하나라도 돌아오면 그 조각은 같은 해시의 내용을 파싱해 만든 것이므로 문서 상태를 `parsed`로
    쓴다(갱신이 `received`로 쓴 뒤 색인 작업이 돌기 전에 지운 문서는 작업이 지워져 상태를 고칠
    작업이 없다).

    문서 상태가 `failed`인 문서는 조각이 모두 돌아와도 작업을 넣는다. 파일을 읽지 못한 문서는 앞서
    만든 조각을 지닌 채 실패로 남는데, 작업이 없으면 복구가 실패 표시를 지우고 다시 읽지 않는다.

    옛 설정의 조각이 돌아온 버전이 있으면 조각이 모두 돌아와도 작업을 넣어 새 설정으로 다시 만들게
    한다. 조각은 바로 검색된다. 그 버전이 만드는 중인 버전이 아니면 `indexed` 대신 `pending`을 쓰고,
    만드는 중인 버전에는 `indexed`를 써 전환을 막지 않는다(qdrant-search 명세 "재색인의 새 규칙").
    작업자가 쓰지 않는 현재 버전(`unservable_current_ids`)에도 `indexed`를 쓴다. `pending`을 쓰면
    그것을 지울 작업이 없어 문서가 '수집 중'에 머문다.

    건너뜀 문서는 조각이 없어 되돌릴 것이 없다. 작업을 넣지 않고 대상 버전마다 조각 0개인
    `indexed`만 다시 쓴다(만드는 중인 버전도 같다. source-sync 명세 "문서 되살리기"가 정한 길이다.
    그래서 재색인 도중에 복구한 건너뜀 문서는 그 재색인의 다시 보기를 받지 않고, 다음 재색인이
    본다). 다만 잠그지 못한 대상 버전이 있으면(`unreached`) 건너뜀 문서도 그 문서의 작업을 하나
    넣는다.

    문서 행은 새 원본을 가리키지 않는다. 낸 값은 넣은 작업의 식별자이고 작업이 없으면 `None`이다."""
    targets = await lock_targets(transaction, document.group_id, Exclusive.NONE, held=held)
    versions = targets.writable
    if document.status is DocumentStatus.SKIPPED:
        await transaction.documents.update(document)
        await transaction.index.delete_archived_chunks(document.id)
        for version in versions:
            await transaction.index.save_state(_restored_state(document, version, 0, now))
        if targets.unreached:
            return await follow_up(transaction, document.id, request_id, now)
        return None
    failed = document.status is DocumentStatus.FAILED
    restored = await transaction.index.restore_archived_chunks(
        document, [version.id for version in versions]
    )
    if restored:
        document = replace(document, status=DocumentStatus.PARSED, skip_reason=None)
    await transaction.documents.update(document)
    await transaction.index.delete_archived_chunks(document.id)
    old_settings = False
    unservable = await unservable_current_ids(
        transaction, document.group_id, await live_index_versions(transaction, document.group_id)
    )
    for version in versions:
        if version.id not in restored:
            continue
        count = restored[version.id]
        state = _restored_state(document, version, count, now)
        if (await transaction.index.summarize_chunks(document.id, version.id)).old_settings:
            old_settings = True
            if version.status is not IndexVersionStatus.BUILDING and version.id not in unservable:
                state = _pending_state(document, version, count, now)
        await transaction.index.save_state(state)
    unrestored = [version for version in versions if version.id not in restored]
    if not unrestored and not targets.unreached and not failed and not old_settings:
        return None
    for version in unrestored:
        if version.status is not IndexVersionStatus.BUILDING:
            await transaction.index.save_state(_pending_state(document, version, 0, now))
    return (await transaction.jobs.enqueue(document.id, request_id, now)).id


async def restore_locked_document(
    transaction: Transaction,
    deleted: Document,
    request_id: UUID,
    now: datetime,
    *,
    held: Collection[UUID] | None = None,
) -> UUID | None:
    """이미 잠근, 지운 문서를 문서 행의 그룹과 내용 그대로 복구한다. 지운 시각과 원천과 함께
    지워졌다는 표시를 비우고 세대를 올린 뒤 `restore_chunks`에 맡긴다."""
    revived = replace(
        deleted,
        deleted_at=None,
        deleted_with_source=False,
        generation=deleted.generation + 1,
        modified_at=now,
    )
    return await restore_chunks(transaction, revived, request_id, now, held=held)


def _restored_state(
    document: Document, version: IndexVersion, chunk_count: int, now: datetime
) -> IndexState:
    """조각이 돌아와 다시 만들 것이 없는 버전(건너뜀 문서는 조각 0개)과 만드는 중인 버전의 색인
    상태다. 만든 내용 해시는 문서의 것과 같다."""
    return IndexState(
        document_id=document.id,
        index_version_id=version.id,
        status=IndexStateStatus.INDEXED,
        chunk_count=chunk_count,
        built_content_hash=document.content_hash,
        error_code=None,
        updated_at=now,
    )


def _pending_state(
    document: Document, version: IndexVersion, chunk_count: int, now: datetime
) -> IndexState:
    return IndexState(
        document_id=document.id,
        index_version_id=version.id,
        status=IndexStateStatus.PENDING,
        chunk_count=chunk_count,
        built_content_hash=None,
        error_code=None,
        updated_at=now,
    )
