"""복원이 덤프를 넣은 같은 트랜잭션에서 하는 손대기(`RestoreTouch`, backup-upgrade 명세 "복원이
데이터에 손대는 것").

여섯을 한다. 평가 실행을 닫는 것과 평가 일정을 끄는 것만 앞의 `DO` 문장이고, 나머지는 끝 문장
하나다.
- 일정이 있는 가져오는 원천(지움 표시가 있어도)을 일시 중지로 돌리고 다음 실행 시각을 비운다.
- 대기 중이거나 도는 동기화의 작업과 기록을 `failed`와 `sync_cancelled`로 닫는다.
- 백업 예약을 모두 끄고 다음 실행 시각을 비운다.
- 대기 중이거나 도는 `backup` 작업을 닫는다. 이 백업을 만든 작업은 `succeeded`, 그 밖의 작업은
  `failed`와 `restore_cancelled`다.
- 대기 중이거나 도는 평가와 판정, 그 작업을 `failed`와 `restore_cancelled`로 닫고, 평가 실행에
  끝난 때와 잰 수를 적는다. 평가의 표가 없는 옛 백업에서는 `eval_runs`를 건너뛴다.
- 평가 일정을 모두 끄고 다음 실행 시각을 비운다(eval-screen 명세 "복원과 백업"). 끈 일정의 짝 이름은
  세션 설정 `rag_engine.disabled_evaluation_schedules`에 JSON으로 두었다가 끝 문장이 찍는다. `DO`
  문장은 값을 돌려주지 못해서다. 평가의 표가 없는 옛 백업에서는 빈 목록이다.

끝 문장은 먼저 바꾸기 전의 상태를 읽어 멈춘 것과 전부터 멈춰 있던 것을 가르고, 두 이름 목록과
함께 한 줄(`RESTORE-TOUCH <JSON>`)로 찍는다. 이 SQL은 덤프의 모양(백업한 릴리스의 표와 칸)에
대고 돈다.
`migrate`보다 먼저이기 때문이다. 표 이름에는 `public.`을 붙인다. 덤프의 SQL이 `search_path`를
비워 두기 때문이다.

찍는 줄은 `psql`의 표준 출력에서 맨 마지막으로 표식이 맞는 줄을 읽는다. 앞의 줄은 덤프의 SQL이 낸
글이라 믿지 않는다.
"""

from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from rag_engine.domain.backup_restore import RestoreTouched

_MARKER: Final = "RESTORE-TOUCH "
# `psql`이 결과를 표 꼴이 아니라 값만 한 줄로 찍게 한다.
_OUTPUT_SETUP: Final = "\\pset tuples_only on\n\\pset format unaligned\n"
# 평가의 표는 eval-screen 이전의 릴리스에 없다. 없는 표를 적은 SQL은 `WITH` 안에서 조건으로
# 건너뛸 수 없어, 표가 있는지 본 뒤에만 고친다. plpgsql은 문장을 돌 때 읽는다.
_TOUCH_EVALUATIONS: Final = """\
DO $$
DECLARE
    disabled json := '[]';
BEGIN
    IF to_regclass('public.eval_runs') IS NOT NULL THEN
        UPDATE public.eval_runs AS runs
        SET status = 'failed', failure_code = 'restore_cancelled', finished_at = now(),
            measured_count = (
                SELECT count(*) FROM public.eval_run_queries AS queries
                WHERE queries.run_id = runs.id AND queries.outcome IS NOT NULL
            )
        WHERE status IN ('queued', 'running');
        UPDATE public.eval_runs
        SET judgment_status = 'failed', judgment_failure_code = 'restore_cancelled',
            judgment_failure_category = NULL, judgment_finished_at = now()
        WHERE judgment_status IN ('queued', 'running');
    END IF;
    IF to_regclass('public.eval_schedules') IS NOT NULL THEN
        WITH off AS (
            UPDATE public.eval_schedules
            SET enabled = false, next_run_at = NULL, updated_at = now()
            WHERE enabled
            RETURNING eval_set_id, knowledge_base_id
        )
        SELECT COALESCE(
            json_agg(sets.name || ' / ' || bases.name ORDER BY sets.name, bases.name), '[]'
        ) INTO disabled
        FROM off
        JOIN public.eval_sets AS sets ON sets.id = off.eval_set_id
        JOIN public.knowledge_bases AS bases ON bases.id = off.knowledge_base_id;
    END IF;
    PERFORM set_config('rag_engine.disabled_evaluation_schedules', disabled::text, false);
END
$$;
"""
_STATEMENT: Final = """\
WITH
sources_before AS (
    SELECT id, name, paused FROM public.sources WHERE kind = 'pull' AND schedule IS NOT NULL
),
stopped AS (
    UPDATE public.sources SET paused = true, next_run_at = NULL
    WHERE id IN (SELECT id FROM sources_before WHERE NOT paused)
    RETURNING name
),
schedules_before AS (
    SELECT id, name, enabled FROM public.backup_schedules
),
disabled AS (
    UPDATE public.backup_schedules SET enabled = false, next_run_at = NULL, updated_at = now()
    WHERE id IN (SELECT id FROM schedules_before WHERE enabled)
    RETURNING name
),
closed_sync_jobs AS (
    UPDATE public.jobs
    SET status = 'failed', last_error_code = 'sync_cancelled', finished_at = now(),
        leased_until = NULL
    WHERE kind = 'sync_source' AND status IN ('queued', 'running')
    RETURNING id
),
closed_sync_records AS (
    UPDATE public.sync_records
    SET status = 'failed', failure_code = 'sync_cancelled', finished_at = now(),
        cancel_requested_at = COALESCE(cancel_requested_at, now())
    WHERE status IN ('queued', 'running')
    RETURNING id
),
finished_backup_job AS (
    UPDATE public.jobs
    SET status = 'succeeded', finished_at = now(), leased_until = NULL
    WHERE kind = 'backup' AND status IN ('queued', 'running') AND id = '{backup_job_id}'::uuid
    RETURNING id
),
cancelled_backup_jobs AS (
    UPDATE public.jobs
    SET status = 'failed', last_error_code = 'restore_cancelled', finished_at = now(),
        leased_until = NULL
    WHERE kind = 'backup' AND status IN ('queued', 'running') AND id <> '{backup_job_id}'::uuid
    RETURNING id
),
closed_evaluation_jobs AS (
    UPDATE public.jobs
    SET status = 'failed', last_error_code = 'restore_cancelled', finished_at = now(),
        leased_until = NULL
    WHERE kind IN ('run_evaluation', 'judge_evaluation') AND status IN ('queued', 'running')
    RETURNING id
)
SELECT '{marker}' || json_build_object(
    'paused_sources',
    (SELECT COALESCE(json_agg(name ORDER BY name), '[]'::json) FROM stopped),
    'already_paused_sources',
    (SELECT COALESCE(json_agg(name ORDER BY name), '[]'::json) FROM sources_before WHERE paused),
    'disabled_schedules',
    (SELECT COALESCE(json_agg(name ORDER BY name), '[]'::json) FROM disabled),
    'already_disabled_schedules',
    (SELECT COALESCE(json_agg(name ORDER BY name), '[]'::json)
     FROM schedules_before WHERE NOT enabled),
    'disabled_evaluation_schedules',
    current_setting('rag_engine.disabled_evaluation_schedules')::json
)::text;
"""


class PostgresRestoreTouch:
    def statements(self, backup_job_id: UUID) -> tuple[str, ...]:
        """손대기의 문장들을 돌릴 차례로 낸다. `psql`의 메타 명령이 없어 데이터베이스 연결로도 돌릴
        수 있다. 손댄 이름의 줄은 끝 문장이 낸다."""
        return (
            _TOUCH_EVALUATIONS,
            _STATEMENT.format(backup_job_id=backup_job_id, marker=_MARKER),
        )

    def sql(self, backup_job_id: UUID) -> str:
        return _OUTPUT_SETUP + "".join(self.statements(backup_job_id))

    def read(self, output: bytes) -> RestoreTouched:
        try:
            text = output.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("손댄 이름을 읽을 수 없다") from None
        # `splitlines()`는 U+2028 같은 문자도 줄 경계로 읽어, 그 문자가 든 원천 이름의 표식 줄을
        # 둘로 쪼갠다. PostgreSQL의 JSON은 그 문자를 이스케이프하지 않는다. `\n`으로만 가른다.
        for line in reversed(text.split("\n")):
            if line.startswith(_MARKER):
                return _parse(line.removeprefix(_MARKER))
        raise ValueError("손댄 이름을 읽을 수 없다")


class _TouchLine(BaseModel):
    """표식 줄의 JSON. 칸이 모자라거나 문자열이 아닌 이름이 있으면 읽지 않는다."""

    model_config = ConfigDict(strict=True)

    paused_sources: list[str]
    already_paused_sources: list[str]
    disabled_schedules: list[str]
    already_disabled_schedules: list[str]
    disabled_evaluation_schedules: list[str]


def _parse(payload: str) -> RestoreTouched:
    try:
        line = _TouchLine.model_validate_json(payload)
    except ValueError:
        raise ValueError("손댄 이름을 읽을 수 없다") from None
    return RestoreTouched(
        tuple(line.paused_sources),
        tuple(line.already_paused_sources),
        tuple(line.disabled_schedules),
        tuple(line.already_disabled_schedules),
        tuple(line.disabled_evaluation_schedules),
    )
