"""`rag-engine backup list`와 `rag-engine backup delete <이름>`의 조립(backup-upgrade 명세 "관리
명령", "백업 파일").

06이 세운 `backup create`의 규약을 같이 따른다. 백업 폴더는 설정 `RAG_BACKUP_DIR`에서 읽고 이름만
받는다. 시작할 때 데이터베이스의 모양 번호를 읽어 이 서버의 번호와 견주고(다르면 두 번호를 알리고
1로 끝난다), 기한이 지난 도는 `backup` 작업을 닫고 남은 `.partial`을 치운 뒤 일한다. 진행과 까닭은
표준 오류로 가고, 표준 출력은 `list`가 찍는 줄만의 것이다. 종료 코드는 0(성공), 1(실패나 거절)이고,
인자가 틀린 2는 인자 해석이 낸다.

`list`는 줄마다 이름, 바이트 수, 상태(`complete`, `failed`, `running`)를 탭으로 갈라 최근 것부터
찍는다. 머리 줄은 없고, 찍는 것은 백업 폴더의 세 꼴 파일뿐이다. 파일이 아직 없는 백업 작업의 줄은
찍지 않는다. 같은 줄기의 파일이 여럿이면 관리 API의 목록과 같은 차례로 한 줄만 찍는다. 바이트 수는
그 파일의 크기다(실패 기록도 그 기록 파일의 크기를 찍는다).

`delete`는 다 된 백업이나 실패 기록을 지우고(같은 이름의 둘이 함께 있으면 둘 다) 확인을 묻지 않는다.
만드는 중인 백업은 거절한다. 꼴이 틀린 이름은 백업 폴더와 데이터베이스에 닿기 전에 거절한다(진입점
`main`도 폴더를 점검하기 전에 `is_backup_name`으로 먼저 거른다).
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Final

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.backup_closing import close_and_log
from rag_engine.adapters.backup_command import (
    EXIT_FAILED,
    EXIT_OK,
    UNREACHABLE,
    note,
    schema_mismatch_text,
)
from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.log_format import configure_logging
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.migrate import head_revision
from rag_engine.adapters.postgres.schema_revision import read_schema_revision
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.settings import Settings
from rag_engine.app.close_interrupted_backups import BackupClosingDeps
from rag_engine.app.delete_backup import delete_backup
from rag_engine.app.list_backups import STATUS_OF_SHAPE, latest_entry_per_stem
from rag_engine.domain.backups import (
    BackupEntry,
    BackupFolderError,
    BackupStem,
    parse_backup_name,
)
from rag_engine.domain.errors import ErrorCode, RequestError, TransientFailure
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import UnitOfWork

_LOGGER = logging.getLogger(__name__)

_NOT_A_NAME: Final = (
    "백업 이름의 꼴이 아닙니다. `rag-engine backup list`가 찍는 이름을 그대로 적으세요"
    " (예: rag-engine-20261206T170000Z-now.backup)"
)
_NOT_FOUND: Final = "그 이름의 백업이 없습니다. `rag-engine backup list`로 이름을 확인하세요"
_IN_PROGRESS: Final = "지금 만들고 있는 백업은 지울 수 없습니다. 끝난 뒤에 지우세요"
_FOLDER_FAILED: Final = "백업 폴더를 읽거나 지우지 못했습니다. 폴더의 권한을 확인하세요"


def _now() -> datetime:
    return datetime.now(UTC)


def is_backup_name(name: str) -> bool:
    """받은 글이 백업 이름의 꼴인지. 폴더나 데이터베이스를 보기 전에 거를 때 쓴다."""
    return parse_backup_name(name) is not None


def refuse_bad_name() -> int:
    """꼴이 틀린 이름을 거절하는 까닭을 알리고 종료 코드를 낸다."""
    note(_NOT_A_NAME)
    return EXIT_FAILED


def line_of(entry: BackupEntry) -> str:
    """`list`가 찍는 한 줄. 이름, 바이트 수, 상태를 탭으로 가른다."""
    status = STATUS_OF_SHAPE[entry.shape]
    return f"{entry.stem.backup_name}\t{entry.size}\t{status.value}"


async def list_backups_command(settings: Settings) -> int:
    """`backup list`를 돌려 종료 코드를 낸다. 백업 폴더를 쓸 수 있는지는 부르는 쪽이 이미 봤다."""

    async def run(_unit_of_work: UnitOfWork, folder: LocalBackupFolder) -> int:
        # 파일이 아직 없는 작업의 줄은 찍지 않으므로 작업 행은 읽지 않는다.
        return await _list(folder)

    return await _run(settings, run)


async def delete_backup_command(settings: Settings, name: str) -> int:
    """`backup delete`를 돌려 종료 코드를 낸다. 이름 꼴은 데이터베이스나 폴더에 닿기 전에 본다."""
    stem = parse_backup_name(name)
    if stem is None:
        return refuse_bad_name()

    async def run(unit_of_work: UnitOfWork, folder: LocalBackupFolder) -> int:
        return await _delete(unit_of_work, folder, stem)

    return await _run(settings, run)


async def _run(
    settings: Settings, action: Callable[[UnitOfWork, LocalBackupFolder], Awaitable[int]]
) -> int:
    configure_logging(settings.log_format, stream="stderr")
    head = head_revision()
    engine = create_engine(settings.database_url)
    try:
        return await _prepared(settings, engine, head, action)
    except TransientFailure:
        # 도는 도중에 데이터베이스가 끊겼다. 접속 주소가 든 글을 옮기지 않는다(원칙 V).
        note(UNREACHABLE)
        return EXIT_FAILED
    finally:
        await engine.dispose()


async def _prepared(
    settings: Settings,
    engine: AsyncEngine,
    head: str,
    action: Callable[[UnitOfWork, LocalBackupFolder], Awaitable[int]],
) -> int:
    try:
        found = await read_schema_revision(engine)
    except (SQLAlchemyError, OSError):
        note(UNREACHABLE)
        return EXIT_FAILED
    if found != head:
        note(schema_mismatch_text(found, head))
        return EXIT_FAILED
    unit_of_work = PostgresUnitOfWork(engine)
    folder = LocalBackupFolder(settings.backup_dir)
    deps = BackupClosingDeps(
        folder, f"backup-command-{new_id()}", float(settings.job_lease_seconds)
    )
    await close_and_log(_LOGGER, unit_of_work, deps, _now())
    return await action(unit_of_work, folder)


async def _list(folder: LocalBackupFolder) -> int:
    try:
        entries = await asyncio.to_thread(folder.scan)
    except BackupFolderError:
        note(_FOLDER_FAILED)
        return EXIT_FAILED
    for entry in latest_entry_per_stem(entries):
        print(line_of(entry), flush=True)
    return EXIT_OK


async def _delete(unit_of_work: UnitOfWork, folder: LocalBackupFolder, stem: BackupStem) -> int:
    try:
        await delete_backup(unit_of_work, folder, stem)
    except RequestError as error:
        if error.code is ErrorCode.BACKUP_NOT_FOUND:
            note(_NOT_FOUND)
        elif error.code is ErrorCode.BACKUP_IN_PROGRESS:
            note(_IN_PROGRESS)
        else:
            raise
        return EXIT_FAILED
    except BackupFolderError:
        note(_FOLDER_FAILED)
        return EXIT_FAILED
    note(f"지웠습니다: {stem.backup_name}")
    return EXIT_OK
