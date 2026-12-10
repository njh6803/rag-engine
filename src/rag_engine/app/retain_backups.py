"""보관 정리(backup-upgrade 명세 "보관 정리", "백업 폴더에 두는 것", ADR 0028 "예약이 만든 것만
스스로 지운다").

예약의 백업이 성공한 직후에 그 작업이 부른다. 그 예약의 ID가 머리 정보에 적힌 다 된 백업을 최근
것부터 세어 보관 개수를 넘는 것을 지운다. 후보는 꼬리가 그 예약의 이름인 파일이고, 그 가운데
머리 정보의 예약 ID가 같은 것만 센다. 같은 이름이어도 머리 정보의 ID가 다르면 지운 예약이 만든
백업이라 세지도 지우지도 않고, 머리 정보를 읽을 수 없는 파일도 이 예약의 것이라 믿지 않아 그대로
둔다. 머리 정보는 파일의 앞머리만 읽는다.

같은 때에 그 예약의 실패 기록 가운데, 남긴 백업 가운데 가장 오래된 것보다 오래된 것을 함께
지운다. 실패 기록이 끝없이 쌓이지 않게 하려는 것이다. 예약의 ID가 다르거나 빈 기록(지운 예약의
기록, 작업 행 없이 남은 `.partial`을 치운 기록)은 사람이 목록에서 지우므로 건드리지 않는다.

예약이 지워졌거나 꺼져 있으면 아무것도 지우지 않는다. 도는 동안 예약을 끄거나 지워도 돌던 백업은
끝까지 만들고 정리만 하지 않는다. 폴더를 훑지 못하거나 하나를 지우지 못하는 폴더 오류는 삼키고
나머지를 지운다. 데이터베이스를 읽지 못하는 것처럼 그 밖의 예외는 막지 않으므로 부르는 쪽
(`create_backup`)이 잡아 로그로 남기고 만든 백업은 성공으로 둔다. 파일 시스템 호출은 스레드로 넘겨
이벤트 루프를 막지 않는다. 지운 파일의 이름은 부르는 쪽이 로그에 남긴다.
"""

import asyncio
from datetime import datetime
from uuid import UUID

from rag_engine.domain.backup_schedules import BackupSchedule
from rag_engine.domain.backups import (
    BackupEntry,
    BackupFolderError,
    BackupShape,
    BackupStem,
)
from rag_engine.domain.ports import BackupFolder, UnitOfWork


async def retain_backups(
    unit_of_work: UnitOfWork,
    folder: BackupFolder,
    schedule_id: UUID,
    *,
    keep: BackupStem | None = None,
) -> list[str]:
    """그 예약이 켜져 있으면 보관 개수를 넘는 백업과 오래된 실패 기록을 지우고 지운 파일의 이름을
    지운 차례대로 낸다. 꺼졌거나 지워진 예약이면 아무것도 지우지 않고 빈 목록이다. 폴더를 훑지
    못하면 아무것도 지우지 않는다. `keep`은 방금 만든 백업의 줄기다. 시계가 거꾸로 가서 옛 백업의
    줄기 시각이 더 늦어도 이 백업은 늘 남기는 쪽에 센다."""
    async with unit_of_work.begin() as transaction:
        schedule = await transaction.backup_schedules.find_enabled(schedule_id)
    if schedule is None:
        return []
    return await asyncio.to_thread(_retain, folder, schedule, keep)


def _retain(folder: BackupFolder, schedule: BackupSchedule, keep: BackupStem | None) -> list[str]:
    try:
        entries = folder.scan()
    except BackupFolderError:
        return []
    owned = _owned_backups(folder, entries, schedule)
    if keep is not None and keep in owned:
        owned = [keep, *(stem for stem in owned if stem != keep)]
    kept = owned[: schedule.retention]
    deleted = [stem.backup_name for stem in owned[schedule.retention :] if _delete(folder, stem)]
    if kept:
        oldest_kept = min(stem.started_at for stem in kept)
        deleted.extend(_delete_old_failures(folder, entries, schedule, oldest_kept))
    return deleted


def _owned_backups(
    folder: BackupFolder, entries: list[BackupEntry], schedule: BackupSchedule
) -> list[BackupStem]:
    """이 예약이 만든 다 된 백업의 줄기를 최근 것부터 낸다."""
    owned: list[BackupStem] = []
    for entry in entries:
        if entry.shape is not BackupShape.BACKUP or entry.stem.tail != schedule.name:
            continue
        try:
            header = folder.read_header(entry.stem)
        except BackupFolderError:
            continue
        if header is not None and header.schedule_id == schedule.id:
            owned.append(entry.stem)
    return sorted(owned, key=lambda stem: (stem.started_at, stem.text), reverse=True)


def _delete_old_failures(
    folder: BackupFolder,
    entries: list[BackupEntry],
    schedule: BackupSchedule,
    oldest_kept: datetime,
) -> list[str]:
    backed_up = {entry.stem for entry in entries if entry.shape is BackupShape.BACKUP}
    deleted: list[str] = []
    for entry in entries:
        stem = entry.stem
        if entry.shape is not BackupShape.FAILED or stem.tail != schedule.name:
            continue
        if stem.started_at >= oldest_kept or stem in backed_up:
            continue
        try:
            detail = folder.read_failure(stem)
        except BackupFolderError:
            continue
        if detail is None or detail.schedule_id != schedule.id:
            continue
        if _delete(folder, stem):
            deleted.append(stem.failure_name)
    return deleted


def _delete(folder: BackupFolder, stem: BackupStem) -> bool:
    """줄기의 파일을 지운다. 지우지 못했거나 이미 없으면 거짓이다."""
    try:
        return folder.delete_finished(stem)
    except BackupFolderError:
        return False
