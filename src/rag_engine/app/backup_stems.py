"""백업 줄기를 정하는 두 가지 일(backup-upgrade 명세 "백업 폴더에 두는 것").

끊긴 백업을 닫는 쪽(`close_interrupted_backups`)과 백업을 만드는 쪽(`create_backup`)이 같은 규칙으로
줄기를 정해야 한 작업의 세 꼴 파일이 같은 줄기를 쓴다. 둘은 서로를 부르지 않으므로 규칙을 이
모듈에 둔다.
"""

from rag_engine.domain.backups import (
    BackupJobOptions,
    BackupStem,
    BackupTrigger,
    parse_backup_file_name,
)
from rag_engine.domain.ports import BackupFolder, UnitOfWork


def stem_of(options: BackupJobOptions) -> BackupStem | None:
    """작업 행의 옵션 칸에 적힌 줄기. 적히지 않았거나 줄기의 꼴이 아니면 `None`이다."""
    if options.stem is None:
        return None
    parsed = parse_backup_file_name(f"{options.stem}.backup")
    return None if parsed is None else parsed[0]


async def tail_of(unit_of_work: UnitOfWork, options: BackupJobOptions) -> str | None:
    """줄기의 꼬리. 예약이 시켰으면 그 예약의 이름이고, '지금 백업'이면 `now`, 명령이면 `command`다.
    예약이 지워졌거나 예약의 ID가 비어 있으면 알 수 없어 `None`이다. 예약이 꺼졌는지는 보지
    않는다. 끊긴 백업을 닫는 쪽이 이미 만든 파일의 이름을 알아낼 때 쓴다. 새로 만들 백업의 이름은
    꺼짐까지 보는 `tail_if_enabled`로 정한다."""
    if options.trigger is not BackupTrigger.SCHEDULE:
        return options.trigger.value
    if options.schedule_id is None:
        return None
    async with unit_of_work.begin() as transaction:
        return await transaction.backup_schedules.name_of(options.schedule_id)


async def tail_if_enabled(unit_of_work: UnitOfWork, options: BackupJobOptions) -> str | None:
    """백업을 만들 때 쓰는 줄기의 꼬리. 예약이 시켰으면 켜져 있는 그 예약의 이름이고, 꺼졌거나
    지워졌거나 예약의 ID가 없으면 `None`이다. 예약이 아니면 `now`나 `command`다. 꺼진 예약은 이미
    넣어 둔 작업이 있어도 백업을 만들지 않는다(명세 "백업 예약"). 이미 만든 파일의 이름을 알아낼
    때는 꺼짐을 보지 않는 `tail_of`를 쓴다."""
    if options.trigger is not BackupTrigger.SCHEDULE:
        return options.trigger.value
    if options.schedule_id is None:
        return None
    async with unit_of_work.begin() as transaction:
        return await transaction.backup_schedules.name_if_enabled(options.schedule_id)


def free_stem(folder: BackupFolder, stem: BackupStem) -> BackupStem:
    """같은 줄기의 파일이 세 꼴 가운데 어느 꼴로든 이미 있으면 시각을 1초씩 늦춰 빈 줄기를 잡는다.
    스레드를 막으므로 이벤트 루프 밖에서 부른다."""
    while folder.stem_taken(stem):
        stem = stem.delayed(1)
    return stem
