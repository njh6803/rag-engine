"""이미 맞게 만든 색인 버전을 고른다(qdrant-search 명세 "재색인의 새 규칙"). 작업자는 이 버전의
조각을 다시 만들지 않는다. 그래서 재색인이 검색에 쓰는 버전까지 다시 임베딩하지 않는다.

조건은 다섯이고 모두 맞아야 한다. 저장해 둔 파싱 결과를 그대로 썼고, 색인 상태가 `indexed`이고, 색인
상태의 내용 해시가 문서의 것과 같고, 조각이 있고, 옛 설정의 조각이 아니다. 첫째 조건 가운데 이번
시도가 파싱했는지는 부르는 쪽이 가르고, 앞선 시도가 파싱한 것은 시각으로 여기서 가른다.
"""

from collections.abc import Iterable
from datetime import datetime
from uuid import UUID

from rag_engine.domain.entities import IndexStateStatus, IndexVersion
from rag_engine.domain.ports import Transaction


async def built_version_ids(
    transaction: Transaction,
    document_id: UUID,
    versions: Iterable[IndexVersion],
    content_hash: str,
    parsed_at: datetime,
) -> set[UUID]:
    """`versions` 가운데 이미 맞게 만든 버전의 ID를 낸다. `parsed_at`은 저장해 둔 파싱 결과를 쓴
    때다. 색인 상태를 그보다 먼저 썼으면 그 조각은 앞의 파싱 결과로 만든 것이다. 파싱을 새로 한
    시도가 조각을 쓰기 전에 일시 실패하면 다음 시도가 새 파싱 결과를 그대로 쓰기 때문에 시각도
    본다."""
    built: set[UUID] = set()
    for version in versions:
        state = await transaction.index.get_state(document_id, version.id)
        if (
            state is None
            or state.status is not IndexStateStatus.INDEXED
            or state.built_content_hash != content_hash
            or state.updated_at < parsed_at
        ):
            continue
        if await transaction.index.count_chunks(document_id, version.id) == 0:
            continue
        if await transaction.index.has_old_settings_chunks(document_id, version.id):
            continue
        built.add(version.id)
    return built
