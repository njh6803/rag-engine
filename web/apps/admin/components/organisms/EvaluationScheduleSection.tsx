// 짝 화면의 "일정" 구역(eval-screen 명세 "화면"의 "짝과 일정", 그려 둔 보드 pair, pair-nobase, 티켓 20). 일정이 없으면 만드는
// 안내이고, 있으면 머리에 "일정 켜기" 스위치와 "일정 수정", 아래에 때, 다음 실행, 알리는 하락 폭, 잴 곳, LLM 판정이다. 꺼진
// 일정은 스위치의 "꺼짐"과 "다음 실행 없음"이다. 서버 요청은 모르고 처리기로 받는다.

import { Button, Switch } from "@rag-engine/ui";
import { useId } from "react";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { EvaluationSchedule } from "../../api/evaluations/schedules";
import { judgeToggleText } from "../../format/evaluationJudgments";
import { scheduleTime } from "../../format/evaluationSchedules";
import { monthDayTime } from "../../format/time";
import { FailureAlert } from "../molecules/FailureAlert";
import { TermRow } from "../molecules/TermRow";

interface EvaluationScheduleSectionProps {
  /** 짝의 일정. 없으면 null 이다. */
  readonly schedule: EvaluationSchedule | null;
  /** 일정으로 돈 가장 최근 실행이 기준 실행과 함께 든 질의가 없어 떨어졌는지 가리지 못한다. */
  readonly incomparable: boolean;
  /** 켜고 끄는 요청이 가는 중이다. */
  readonly toggling: boolean;
  /** 마지막으로 켜고 끄지 못한 까닭. 없으면 null 이다. */
  readonly toggleFailure: RequestFailure | null;
  readonly onToggle: (enabled: boolean) => void;
  readonly onCreate: () => void;
  readonly onEdit: () => void;
}

function Rows({ schedule }: { readonly schedule: EvaluationSchedule }) {
  const { text, raw } = scheduleTime(schedule.schedule);
  return (
    <dl className="m-0 flex flex-col gap-2 text-body">
      <TermRow term="때">
        {raw ? null : <span>{text}</span>}
        <code className="font-mono text-mono text-text-muted">{schedule.schedule}</code>
      </TermRow>
      <TermRow term="다음 실행">
        {schedule.next_run_at === null ? (
          "다음 실행 없음"
        ) : (
          <span className="font-mono text-mono">{monthDayTime(schedule.next_run_at)}</span>
        )}
      </TermRow>
      <TermRow term="알리는 하락 폭">
        <span className="font-mono text-mono">{String(schedule.drop_threshold)}</span>
      </TermRow>
      <TermRow term="잴 곳">{schedule.rerank ? "리랭크 뒤까지" : "합친 뒤까지"}</TermRow>
      <TermRow term="LLM 판정">{judgeToggleText(schedule.judge)}</TermRow>
    </dl>
  );
}

export function EvaluationScheduleSection({
  schedule,
  incomparable,
  toggling,
  toggleFailure,
  onToggle,
  onCreate,
  onEdit,
}: EvaluationScheduleSectionProps) {
  const id = useId();
  const rejected = toggleFailure === null ? null : describeFailure(toggleFailure);
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id={id} className="text-body font-semibold">
          일정
        </h2>
        {schedule === null ? null : (
          <div className="flex flex-wrap items-center gap-3">
            <Switch
              label="일정 켜기"
              checked={schedule.enabled}
              disabled={toggling}
              onChange={onToggle}
            />
            <Button variant="secondary" onClick={onEdit}>
              일정 수정
            </Button>
          </div>
        )}
      </div>
      {rejected === null ? null : (
        <FailureAlert
          title="일정을 바꾸지 못했습니다"
          message={rejected.message}
          requestId={rejected.requestId}
        />
      )}
      <div className="flex flex-col items-start gap-3 rounded-l border border-border bg-bg-raised p-4">
        {schedule === null ? (
          <>
            <p className="text-body font-semibold">일정이 없습니다</p>
            <p className="text-body text-text-muted">
              정해 둔 때마다 평가를 돌리고, 기준 실행보다 떨어지면 대시보드에 알립니다.
            </p>
            <Button variant="secondary" onClick={onCreate}>
              일정 생성
            </Button>
          </>
        ) : (
          <>
            <Rows schedule={schedule} />
            {incomparable ? (
              <p className="text-small text-text-muted">
                기준 실행과 함께 든 질의가 없어 떨어졌는지 알리지 못합니다. 기준을 새로 정하세요.
              </p>
            ) : null}
          </>
        )}
      </div>
    </section>
  );
}
