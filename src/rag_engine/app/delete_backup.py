"""백업 지우기(backup-upgrade 명세 "관리 API"의 `delete_backup`, "관리 명령"의 `backup delete`).

다 된 백업이나 실패 기록을 이름으로 지운다. 같은 이름의 다 된 백업과 실패 기록이 함께 있으면 둘 다
지운다. 만드는 중인 백업은 지우지 않는다. 만드는 중인 백업은 `.partial`과, 대기 중이거나 도는 백업
작업에 적힌 줄기와 같은 줄기의 다 된 백업이나 실패 기록이다. 작업을 닫기 전에 그 파일을 지우면 닫는
쪽이 `interrupted` 기록을 놓아 지운 백업이 실패 기록으로 되살아나기 때문이다.

받은 이름이 꼴에 맞는지는 부르는 쪽이 `parse_backup_name`으로 가려 줄기를 넘긴다. 파일 시스템
호출은 스레드로 넘겨 이벤트 루프를 막지 않는다.
"""

import asyncio

from rag_engine.app.backup_stems import stem_of
from rag_engine.domain.backups import BackupJobOptions, BackupShape, BackupStem
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import BackupFolder, UnitOfWork

_FINISHED = frozenset({BackupShape.BACKUP, BackupShape.FAILED})


async def delete_backup(unit_of_work: UnitOfWork, folder: BackupFolder, stem: BackupStem) -> None:
    """그 줄기의 다 된 백업과 실패 기록을 지운다. 만드는 중이면 `backup_in_progress`, 지울 파일이
    없으면 `backup_not_found`다(`RequestError`). 링크와 폴더는 훑기에 나오지 않아 없는 것으로
    본다. 폴더를 훑거나 지우지 못하면 `BackupFolderError`다."""
    entries = await asyncio.to_thread(folder.scan)
    shapes = {entry.shape for entry in entries if entry.stem == stem}
    if BackupShape.PARTIAL in shapes:
        raise _in_progress()
    if not shapes & _FINISHED:
        raise _not_found()
    if await _active_stem_text(unit_of_work) == stem.text:
        raise _in_progress()
    if not await asyncio.to_thread(folder.delete_finished, stem):
        raise _not_found()


async def _active_stem_text(unit_of_work: UnitOfWork) -> str | None:
    async with unit_of_work.begin() as transaction:
        job = await transaction.jobs.find_active_backup()
    if job is None:
        return None
    try:
        stem = stem_of(BackupJobOptions.from_mapping(job.options))
    except ValueError:
        return None
    return None if stem is None else stem.text


def _in_progress() -> RequestError:
    return RequestError(ErrorCode.BACKUP_IN_PROGRESS, "만드는 중인 백업은 지울 수 없다")


def _not_found() -> RequestError:
    return RequestError(ErrorCode.BACKUP_NOT_FOUND, "그 이름의 백업이 없다")
