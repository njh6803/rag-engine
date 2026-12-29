"""저장소의 사본에 두 규칙을 더한다: 옛 조각 옮겨 담기, 하나도 성공하지 못한 재색인은 바꾸지 않기.

쓰는 법: patch_carry.py <저장소 사본의 폴더>   (커밋 025004b의 코드에 맞춰 두었다)
"""

import pathlib
import sys

root = pathlib.Path(sys.argv[1]) / "src/rag_engine"


def put(path: str, *pairs: tuple[str, str], tail: str = "") -> None:
    target = root / path
    text = target.read_text(encoding="utf-8")
    for old, new in pairs:
        assert text.count(old) == 1, (path, old, text.count(old))
        text = text.replace(old, new)
    target.write_text(text + tail, encoding="utf-8")


put(
    "app/index_failure.py",
    (
        "    await transaction.index.delete_chunks(document_id, version.id)\n",
        "    await transaction.index.delete_chunks(document_id, version.id)\n"
        "    kept = await _carry_over(transaction, document_id, version)\n",
    ),
    ("            chunk_count=0,\n", "            chunk_count=kept,\n"),
    tail='''

async def _carry_over(transaction: Transaction, document_id: UUID, version: IndexVersion) -> int:
    """만드는 중인 버전이고 현재 버전과 모델이 같으면, 지금 내용으로 만든 옛 조각을 옮긴다."""
    document = await transaction.documents.lock(document_id)
    if version.status is not IndexVersionStatus.BUILDING or version.knowledge_base_id is None:
        return 0
    if document is None:
        return 0
    for source in await transaction.catalog.list_live_index_versions(version.knowledge_base_id):
        same = (source.embedding_model, source.embedding_dimensions) == (
            version.embedding_model,
            version.embedding_dimensions,
        )
        if source.status is IndexVersionStatus.CURRENT and same:
            return await transaction.index.carry_over_chunks(
                document_id, source.id, version.id, document.content_hash
            )
    return 0
''',
)

SWITCH = (
    "    await transaction.catalog.switch_current_version(version.knowledge_base_id, version.id)\n"
)
put(
    "app/version_switch.py",
    (
        SWITCH,
        "    failed = counts.get(IndexStateStatus.FAILED, 0)\n"
        "    if failed > 0 and counts.get(IndexStateStatus.INDEXED, 0) == 0:\n"
        "        await transaction.catalog.retire_index_version(version.id)\n"
        "        return\n" + SWITCH,
    ),
)

put(
    "adapters/postgres/catalog.py",
    (
        "    async def switch_current_version(",
        """    async def retire_index_version(self, version_id: UUID) -> None:
        await self._connection.execute(
            sa.update(tables.index_versions)
            .where(tables.index_versions.c.id == version_id)
            .values(status=IndexVersionStatus.RETIRED.value, retired_at=sa.func.now())
        )

    async def switch_current_version(""",
    ),
)

put(
    "adapters/postgres/vector_index.py",
    (
        "    async def update_chunk_copies(",
        """    async def carry_over_chunks(
        self, document_id: UUID, source_id: UUID, target_id: UUID, content_hash: str
    ) -> int:
        columns = (
            "ordinal, text, token_count, location, embedding, keywords, source_content_hash,"
            " group_id, updated_at, effective_date, access_groups"
        )
        result = await self._connection.execute(
            sa.text(
                f"INSERT INTO chunks (id, document_id, index_version_id, {columns})"
                f" SELECT uuidv7(), document_id, :target, {columns} FROM chunks"
                " WHERE document_id = :document AND index_version_id = :source"
                " AND source_content_hash = :hash"
            ),
            {
                "target": target_id,
                "document": document_id,
                "source": source_id,
                "hash": content_hash,
            },
        )
        return result.rowcount

    async def update_chunk_copies(""",
    ),
)
print("고침")
