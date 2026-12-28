"""평가 세트의 관리 API 시험이 쓰는 문서(eval-screen 티켓 05). 기대 근거를 저장하려면 그 문서가
있어야 해서, 수집을 거치지 않고 문서와 파싱 결과를 SQL로 넣는다."""

import json
from datetime import datetime
from uuid import UUID

import psycopg

from rag_engine.domain.identifiers import new_id


def seed_document(database_url: str, source: str, key: str, *, at: datetime) -> UUID:
    """원천(없으면 만든다)과 아직 파싱되지 않은 문서를 넣고 문서의 ID를 낸다."""
    document_id = new_id()
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "INSERT INTO sources (id, name, kind) VALUES (%s, %s, 'push')"
            " ON CONFLICT (name) DO NOTHING",
            (new_id(), source),
        )
        connection.execute(
            "INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes,"
            " content_hash, updated_at, status, generation, created_at, modified_at)"
            " SELECT %s, sources.id, %s, groups.id, %s, 'text/markdown', 1, 'h', %s, 'received',"
            " 1, %s, %s FROM sources, groups WHERE sources.name = %s AND groups.is_default",
            (document_id, key, key, at, at, at, source),
        )
    return document_id


def seed_content(
    database_url: str, document_id: UUID, *blocks: tuple[str, int | None], parsed_at: datetime
) -> None:
    """(글, 쪽)의 문단으로 지은 파싱 결과를 넣고 문서를 파싱을 마친 상태로 만든다. 이미 있으면
    바꾼다."""
    body = [
        {"kind": "paragraph", "text": text, "level": None, "page": page, "ordinal": ordinal}
        for ordinal, (text, page) in enumerate(blocks)
    ]
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "INSERT INTO document_contents (document_id, parser_name, parser_interface_version,"
            " parser_library_version, blocks, parsed_content_hash, text_hash, parsed_at)"
            " VALUES (%s, '시험', '1', '1', %s, 'h', 'h', %s)"
            " ON CONFLICT (document_id) DO UPDATE"
            " SET blocks = excluded.blocks, parsed_at = excluded.parsed_at",
            (document_id, json.dumps(body, ensure_ascii=False), parsed_at),
        )
        connection.execute("UPDATE documents SET status = 'parsed' WHERE id = %s", (document_id,))


def mark_document_deleted(database_url: str, document_id: UUID, *, at: datetime) -> None:
    with psycopg.connect(database_url) as connection:
        connection.execute("UPDATE documents SET deleted_at = %s WHERE id = %s", (at, document_id))


def mark_source_deleted(database_url: str, source: str, *, at: datetime) -> None:
    with psycopg.connect(database_url) as connection:
        connection.execute("UPDATE sources SET deleted_at = %s WHERE name = %s", (at, source))


def purge_source(database_url: str, source: str) -> None:
    """원천과 그 문서의 행을 없앤다. 지운 원천의 정리가 끝난 뒤의 모습이다."""
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "DELETE FROM documents USING sources"
            " WHERE documents.source_id = sources.id AND sources.name = %s",
            (source,),
        )
        connection.execute("DELETE FROM sources WHERE name = %s", (source,))
