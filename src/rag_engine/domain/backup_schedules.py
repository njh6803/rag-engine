"""백업 예약의 값과 규칙(backup-upgrade 명세 "백업 예약", "관리 API").

예약은 이름, 일정(cron 표현식 다섯 칸), 보관 개수, 켜짐 여부, 다음 실행 시각으로 이루어진다. 이
모듈은 저장소도 시계도 모른다. 이름과 보관 개수의 규칙과 예약 하나의 값만 안다.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final
from uuid import UUID

from rag_engine.domain.backups import BackupTrigger

# 예약의 이름이 맞아야 하는 꼴. 관리 API가 경로 인자와 본문의 `name`에 `pattern`으로 걸어 계약
# 파일에 싣는다. 파일 이름의 꼬리와 같은 꼴이다.
SCHEDULE_NAME_PATTERN: Final = r"^[a-z0-9][a-z0-9-]{0,31}$"
# 손으로 만든 백업의 꼬리와 겹치므로 예약의 이름으로 쓰지 못한다. 정규식이 아니라 값으로 거절한다
# (pydantic 모델의 `pattern`에 두 낱말을 빼는 앞보기 꼴을 넣으면 모델을 만들 때 `SchemaError`가
# 난다).
RESERVED_NAMES: Final = frozenset({BackupTrigger.NOW.value, BackupTrigger.COMMAND.value})
RETENTION_MIN: Final = 1
RETENTION_MAX: Final = 100
DEFAULT_RETENTION: Final = 7
# 일정을 미리 볼 때 내는 실행 시각의 수.
PREVIEW_COUNT: Final = 3


@dataclass(frozen=True, slots=True)
class BackupSchedule:
    """백업 예약 하나. `next_run_at`은 꺼져 있으면 비어 있고, 켜져 있으면 다음 실행
    시각(UTC)이다."""

    id: UUID
    name: str
    schedule: str
    retention: int
    enabled: bool
    next_run_at: datetime | None
    created_at: datetime
    updated_at: datetime


def is_reserved_name(name: str) -> bool:
    """`now`나 `command`이면 참이다."""
    return name in RESERVED_NAMES
