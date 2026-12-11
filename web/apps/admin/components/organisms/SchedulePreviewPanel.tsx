// 일정 고르기 아래의 풀이 한 줄과 다음 실행 세 번(backup-upgrade 명세 "화면", 그려 둔 보드 cmp-schedule, 티켓 14). 풀이는 화면이
// 만든 글(`매일 02:00에 백업합니다.`)이고 풀이가 없는 표현식은 줄을 비운다. 다음 실행은 서버가 셈한 시각(UTC)을 응답의 시간대로
// 적은 것이다. 표현식이 맞지 않다는 말(칸 수, 서버가 쓴 글)은 이 패널이 아니라 직접 쓰기 칸 아래에 서므로 여기서는 보이지 않는다.
//
// 이 부품은 서버 요청을 모른다. 미리 보기의 상태(`SchedulePreviewState`)와 표현식을 받아 그린다.
import type { SchedulePreviewState } from "../../hooks/queries/backups";
import { backupScheduleWords } from "../../format/backupSchedule";
import { monthDayTimeIn } from "../../format/time";

interface SchedulePreviewPanelProps {
  /** 고른 일정의 표현식. 풀이를 만드는 데 쓴다. */
  readonly expression: string;
  readonly state: SchedulePreviewState;
}

export function SchedulePreviewPanel({ expression, state }: SchedulePreviewPanelProps) {
  if (state.kind === "rejected") {
    return null;
  }
  const sentence = backupScheduleWords(expression).sentence;
  return (
    <div
      aria-live="polite"
      className="flex flex-col gap-2 rounded-m border border-border bg-bg-raised p-3"
    >
      {sentence === null ? null : <p className="text-body">{sentence}</p>}
      {state.kind === "ready" ? (
        <div className="flex flex-col gap-1">
          <p className="text-small text-text-muted">{`다음 실행(${state.timezone})`}</p>
          <ol aria-label="다음 실행" className="m-0 flex list-none flex-col gap-1 p-0">
            {state.runs.map((run) => (
              <li key={run} className="font-mono text-mono">
                {monthDayTimeIn(run, state.timezone)}
              </li>
            ))}
          </ol>
        </div>
      ) : null}
      {state.kind === "loading" ? (
        <p className="text-small text-text-muted">다음 실행을 계산하는 중입니다.</p>
      ) : null}
      {state.kind === "failed" ? (
        <p className="text-small text-text-muted">다음 실행을 읽지 못했습니다.</p>
      ) : null}
      {state.kind === "idle" ? (
        <p className="text-small text-text-muted">일정을 적으면 다음 실행을 보여 줍니다.</p>
      ) : null}
    </div>
  );
}
