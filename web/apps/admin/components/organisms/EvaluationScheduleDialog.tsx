"use client";

// 평가 일정의 생성 창과 수정 창(eval-screen 명세 "일정과 알림"과 "화면", 그려 둔 보드 sched-new, sched, 티켓 20, 24). 생성 창은
// 일정, 리랭크까지 잴지, 알리는 하락 폭, 끝나면 LLM으로 판정할지를 고른다. 수정 창은 여기에 켜고 끄는 스위치와 "일정 삭제"를 더한다. 평가 세트와
// 지식베이스는 글로만 보이고 바꾸지 못한다. 일정 고르기는 원천과 백업 예약과 같은 부품에서
// "일정 없음"을 뺀 것이고, 고른 틀은 화면이 cron 표현식으로 바꿔 보낸다. 풀 수 없는 표현식의 일정은 "직접 쓰기"로 열린다.
//
// 이 부품은 서버 요청을 모른다. 요청은 `onSave` 와 `preview` 로 받는다. 틀린 일정은 서버가 판정해 직접 쓰기 칸 아래에 서고,
// 칸을 가리지 못한 실패는 창 안의 알림이다. 요청이 가는 동안에는 창을 닫지 않는다.

import { Alert, Button, Switch, TextField } from "@rag-engine/ui";
import { useId, useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import type { EvaluationSchedule, SchedulePreview } from "../../api/evaluations/schedules";
import type { RunRow } from "../../api/evaluations/runs";
import { fieldCountMessage, SCHEDULE_EMPTY } from "../../format/backupSchedule";
import { finalStage } from "../../format/evaluationResults";
import {
  DEFAULT_DROP_THRESHOLD,
  evaluationScheduleSentence,
  THRESHOLD_INVALID,
  thresholdHelp,
  thresholdOf,
} from "../../format/evaluationSchedules";
import type { JudgeLock } from "../../format/evaluationJudgments";
import { draftOf, expressionOf, type ScheduleDraft } from "../../format/schedule";
import { count } from "../../format/time";
import { useSchedulePreview } from "../../hooks/queries/backups";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { JudgeCheckbox } from "../molecules/JudgeCheckbox";
import { TermRow } from "../molecules/TermRow";
import { SchedulePicker, ScheduleTimezoneNote } from "./SchedulePicker";
import { SchedulePreviewPanel } from "./SchedulePreviewPanel";

/** 새 일정의 일정 고르기가 처음 가리키는 일정(매주 월요일 03:00). */
const DEFAULT_SCHEDULE = "0 3 * * 1";

/** 창에서 고른 값. */
export interface ScheduleValues {
  readonly schedule: string;
  readonly rerank: boolean;
  readonly dropThreshold: number;
  readonly judge: boolean;
  /** 수정 창의 스위치. 바꾸지 않았으면 null 이다. 생성 창은 늘 null 이다. */
  readonly enabled: boolean | null;
}

interface EvaluationScheduleDialogProps {
  readonly setName: string;
  readonly queryCount: number;
  readonly knowledgeBaseId: string;
  readonly knowledgeBaseName: string;
  /** 판정 칸이 잠긴 까닭. 걸 수 있으면 null 이다. */
  readonly judgeLock: JudgeLock;
  /** 고칠 일정. 없으면(null) 새 일정을 만든다. */
  readonly schedule: EvaluationSchedule | null;
  /** 기준 실행. 없으면 null 이다. */
  readonly baseline: RunRow | null;
  /** 리랭커 서버가 있는가. 읽기 전이면 null 이다. */
  readonly rerankerInstalled: boolean | null;
  /** 지식베이스가 리랭커를 쓰는가. 새 일정의 "리랭크까지 재기"의 처음 값이다. */
  readonly rerankerEnabled: boolean;
  readonly preview: (expression: string) => Promise<SchedulePreview>;
  readonly onSave: (values: ScheduleValues) => Promise<void>;
  /** 수정 창의 "일정 삭제". 생성 창에서는 부르지 않는다. */
  readonly onDelete: () => void;
  readonly onClose: () => void;
}

/** 서버가 일정을 거절한 글. 다른 실패면 null 이다. */
function scheduleRejection(failure: RequestFailure): string | null {
  const issue = failure.issues.find(
    (found) => found.type === "invalid_schedule" && found.loc.includes("schedule"),
  );
  return issue === undefined ? null : issue.msg;
}

interface Issues {
  readonly schedule?: string;
  readonly threshold?: string;
  readonly rest?: RequestFailure;
}

export function EvaluationScheduleDialog({
  setName,
  queryCount,
  knowledgeBaseId,
  knowledgeBaseName,
  judgeLock,
  schedule,
  baseline,
  rerankerInstalled,
  rerankerEnabled,
  preview,
  onSave,
  onDelete,
  onClose,
}: EvaluationScheduleDialogProps) {
  const ids = useId();
  const editing = schedule !== null;
  const [draft, setDraft] = useState<ScheduleDraft>(() =>
    draftOf(schedule?.schedule ?? DEFAULT_SCHEDULE),
  );
  const [chosenRerank, setChosenRerank] = useState<boolean | null>(null);
  const [threshold, setThreshold] = useState(
    String(schedule?.drop_threshold ?? DEFAULT_DROP_THRESHOLD),
  );
  const [chosenEnabled, setChosenEnabled] = useState<boolean | null>(null);
  const [chosenJudge, setChosenJudge] = useState<boolean | null>(null);
  const [pending, setPending] = useState(false);
  const [issues, setIssues] = useState<Issues>({});

  const rerank =
    chosenRerank ?? schedule?.rerank ?? (rerankerInstalled === true && rerankerEnabled);
  const enabled = chosenEnabled ?? schedule?.enabled ?? true;
  // 걸 수 없는 지식베이스에는 새로 켠 판정을 남기지 않는다(서버가 저장을 거절한다). 저장해 둔 판정은 남긴다.
  const judge =
    (chosenJudge ?? schedule?.judge ?? false) && (judgeLock === null || schedule?.judge === true);
  const expression = expressionOf(draft) ?? "";
  const previewed = useSchedulePreview(expression, preview);
  // 리랭커 서버가 없으면 새로 켤 수 없다. 이미 켜진 일정은 끌 수 있게 둔다.
  const rerankLocked = rerankerInstalled === false && !rerank;
  const stage = finalStage(rerank && baseline?.rerank === true);
  const baselineHit = baseline?.metrics?.stages[stage]?.hit_at_5 ?? null;
  const shownThreshold =
    thresholdOf(threshold) ?? schedule?.drop_threshold ?? DEFAULT_DROP_THRESHOLD;
  let rerankHelp = "리랭크 단계까지 재면 오래 걸립니다. 끄면 합친 뒤 단계까지만 잽니다.";
  if (rerankerInstalled === false) {
    // 이미 리랭크까지 재는 일정은 회차가 시작 확인에 걸려 실패한다(명세 "평가 실행").
    rerankHelp = rerank
      ? "이 설치에는 리랭커 서버가 없어 리랭크까지 재는 회차는 실패합니다. 끄면 합친 뒤 단계까지만 잽니다."
      : "이 설치에는 리랭커 서버가 없어 리랭크 단계를 잴 수 없습니다. 합친 뒤 단계까지만 잽니다.";
  } else if (baseline?.rerank === true) {
    rerankHelp =
      "기준 실행도 리랭크까지 쟀습니다. 끄면 합친 뒤 단계로 견주고, 리랭크 단계에서 생긴 하락은 알 수 없습니다.";
  }

  async function submit(): Promise<void> {
    if (pending) {
      return;
    }
    const kept = thresholdOf(threshold);
    const scheduleProblem = expression === "" ? SCHEDULE_EMPTY : fieldCountMessage(expression);
    if (scheduleProblem !== null || kept === null) {
      setIssues({
        ...(scheduleProblem === null ? {} : { schedule: scheduleProblem }),
        ...(kept === null ? { threshold: THRESHOLD_INVALID } : {}),
      });
      return;
    }
    setPending(true);
    setIssues({});
    try {
      await onSave({
        schedule: expression,
        rerank,
        dropThreshold: kept,
        judge,
        enabled: editing && enabled !== schedule.enabled ? enabled : null,
      });
    } catch (error: unknown) {
      setPending(false);
      if (!(error instanceof RequestFailure)) {
        throw error;
      }
      const rejected = scheduleRejection(error);
      setIssues(rejected === null ? { rest: error } : { schedule: rejected });
      return;
    }
    onClose();
  }

  const rest = issues.rest === undefined ? null : describeFailure(issues.rest);
  return (
    <Dialog
      title={editing ? "평가 일정 수정" : "평가 일정 생성"}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          {editing ? (
            <div className="mr-auto">
              <Button variant="danger" disabled={pending} onClick={onDelete}>
                일정 삭제
              </Button>
            </div>
          ) : null}
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button
            variant="primary"
            loading={pending}
            // 새 일정의 "리랭크까지 재기"는 리랭커 서버가 있는지를 알아야 정해진다.
            disabled={!editing && rerankerInstalled === null}
            onClick={() => {
              void submit();
            }}
          >
            {editing ? "저장" : "일정 생성"}
          </Button>
        </>
      }
    >
      {rest === null ? null : (
        <FailureAlert
          title={editing ? "일정을 수정하지 못했습니다" : "일정을 생성하지 못했습니다"}
          message={rest.message}
          requestId={rest.requestId}
        />
      )}
      {baseline === null ? (
        <Alert tone="info" title="기준 실행이 없습니다">
          일정은 돌지만 기준이 없어 떨어졌는지 알리지 못합니다. 이 짝의 화면에서 기준 실행을
          정하세요.
        </Alert>
      ) : null}
      <dl className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-4 py-3 text-body">
        <TermRow term="평가 세트">{`${setName}, ${count(queryCount)}건`}</TermRow>
        <TermRow term="지식베이스">{knowledgeBaseName}</TermRow>
      </dl>
      <SchedulePicker
        draft={draft}
        disabled={pending}
        allowNone={false}
        error={issues.schedule ?? (previewed.kind === "rejected" ? previewed.message : null)}
        onChange={(next) => {
          setDraft(next);
          setIssues((current) => (current.rest === undefined ? {} : { rest: current.rest }));
        }}
        footer={
          <>
            <SchedulePreviewPanel
              sentence={evaluationScheduleSentence(expression)}
              state={previewed}
            />
            <ScheduleTimezoneNote />
          </>
        }
      />
      <div className="flex flex-col gap-1">
        <label className="flex cursor-pointer items-start gap-2 text-body">
          <input
            type="checkbox"
            checked={rerank}
            disabled={pending || rerankLocked || rerankerInstalled === null}
            aria-describedby={`${ids}-rerank-help`}
            onChange={(event) => {
              setChosenRerank(event.currentTarget.checked);
            }}
            className="mt-1 shrink-0 accent-accent"
          />
          <span>리랭크까지 재기</span>
        </label>
        <p id={`${ids}-rerank-help`} className="pl-6 text-small text-text-muted">
          {rerankHelp}
        </p>
      </div>
      <TextField
        label="알리는 하락 폭"
        value={threshold}
        inputMode="decimal"
        disabled={pending}
        help={thresholdHelp(shownThreshold, baselineHit)}
        error={issues.threshold ?? null}
        onChange={(value) => {
          setThreshold(value);
          setIssues((current) => (current.rest === undefined ? {} : { rest: current.rest }));
        }}
      />
      <JudgeCheckbox
        owner="schedule"
        lock={judgeLock}
        knowledgeBase={{ id: knowledgeBaseId, name: knowledgeBaseName }}
        queryCount={queryCount}
        checked={judge}
        pending={pending}
        onChange={setChosenJudge}
      />
      {editing ? (
        <Switch
          label="일정 켜기"
          checked={enabled}
          disabled={pending}
          onChange={setChosenEnabled}
        />
      ) : (
        <p className="text-small text-text-muted">
          이 짝의 앞 평가가 아직 대기 중이거나 돌고 있으면 그 회차는 시작하지 않고, 지난 평가 실행
          목록에 그렇게 남깁니다.
        </p>
      )}
    </Dialog>
  );
}
