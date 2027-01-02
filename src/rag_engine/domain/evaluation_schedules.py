"""평가 일정의 값(eval-screen 티켓 18, 명세 "일정과 알림").

일정은 평가 세트와 지식베이스의 짝마다 하나다. 때는 cron 표현식 다섯 칸이고, 켜진 일정만 다음 실행
시각을 가진다. `last_enabled_at`은 마지막으로 켠 때이고 떨어짐과 실패의 표시가 읽는다.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final
from uuid import UUID

# 알리는 하락 폭의 기본값. 0보다 크고 1 이하이며 소수 셋째 자리까지다.
DEFAULT_DROP_THRESHOLD: Final = Decimal("0.02")
# 미리 보기가 내는 다음 실행 시각의 수.
PREVIEW_RUNS: Final = 3


@dataclass(frozen=True, slots=True)
class EvaluationSchedule:
    """평가 일정 하나. `rerank`는 회차가 리랭크 뒤까지 잴지, `judge`는 회차가 끝나면 LLM 판정을
    걸지다. 평가 세트와 지식베이스는 만든 뒤에 바꾸지 않는다."""

    id: UUID
    eval_set_id: UUID
    knowledge_base_id: UUID
    rerank: bool
    schedule: str
    enabled: bool
    next_run_at: datetime | None
    last_enabled_at: datetime
    drop_threshold: Decimal
    created_at: datetime
    updated_at: datetime
    judge: bool = False
