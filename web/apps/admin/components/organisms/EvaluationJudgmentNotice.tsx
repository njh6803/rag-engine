// 끝난 평가의 판정 자리(eval-screen 명세 "화면"의 "LLM 판정과 빠진 정답 후보", 그려 둔 보드 judge-locked, judge-nokey,
// judge-going, judge-failed, judge-skipped). 머리와 결과 본문 사이에 서고 상태마다 알리는 것과 할 수 있는 일을 보인다. 단추가
// 잠겼으면 그 까닭을 함께 보인다(읽는 중의 잠깐과 판정 취소의 응답을 기다리는 동안은 까닭 없이 잠긴다). 판정이 끝났으면 여기에는 아무것도 없고 참고 숫자가 "요약" 탭에 붙는다. 서버 요청은 모르고
// 처리기로 받는다. "판정 대기"와 "판정 멈춤"과 "판정 취소됨"은 그림이 없어 명세의 문장과 단추다.

import { Alert, Button } from "@rag-engine/ui";
import Link from "next/link";
import type { ReactNode } from "react";
import type { EvaluationRun } from "../../api/evaluations/runs";
import {
  judgeFailureSentence,
  judgmentCancelledSentence,
  judgmentSkippedSentence,
  judgmentStoppedSentence,
  JUDGMENT_WAITING,
  type JudgeLock,
  lockNotice,
} from "../../format/evaluationJudgments";
import { count } from "../../format/time";
import { ProgressTrack } from "../molecules/ProgressTrack";

const BOX = "flex flex-col gap-3 rounded-l border border-border bg-bg-raised p-4";
const LINK = "text-body text-accent hover:text-text";

interface EvaluationJudgmentNoticeProps {
  readonly run: EvaluationRun;
  readonly lock: JudgeLock;
  readonly cancelling: boolean;
  readonly onJudge: () => void;
  readonly onCancel: () => void;
}

export function EvaluationJudgmentNotice({
  run,
  lock,
  cancelling,
  onJudge,
  onCancel,
}: EvaluationJudgmentNoticeProps) {
  const { judgment } = run;
  const base = run.knowledge_base_name ?? "지식베이스";
  const settings = (
    <Link href={`/knowledge-bases/${run.knowledge_base_id}`} className={LINK}>
      지식베이스 설정으로
    </Link>
  );
  const again = (
    // 보낸 취소의 응답 전에 새 판정을 걸면 늦게 닿은 취소가 그 판정을 멈출 수 있다.
    <Button variant="secondary" disabled={lock !== null || cancelling} onClick={onJudge}>
      다시 판정하기
    </Button>
  );
  const cancel = (
    <Button variant="secondary" loading={cancelling} onClick={onCancel}>
      판정 취소
    </Button>
  );
  // 단추가 잠겼는데 앞의 알림이 그 까닭을 적지 않았으면 잠긴 까닭을 따로 알린다.
  const locked = lock === "reading" ? null : lock;
  const lockAlert = (): ReactNode => {
    if (locked === null) {
      return null;
    }
    const { title, body } = lockNotice(locked, base);
    return (
      <Alert tone="info" title={title} actions={locked === "not_allowed" ? settings : null}>
        {body}
      </Alert>
    );
  };

  switch (judgment.status) {
    case "none":
      return lockAlert();
    case "queued":
      return (
        <div className={BOX}>
          <p className="text-body">{JUDGMENT_WAITING}</p>
          <div>{cancel}</div>
        </div>
      );
    case "running": {
      const { measured, total } = judgment.progress;
      return (
        <div className={BOX}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-body font-medium">LLM이 판정하고 있습니다</span>
            <span className="text-body">{`${count(total)}건 중 ${count(measured)}건`}</span>
          </div>
          <ProgressTrack label="판정 진행" measured={measured} total={total} />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-small text-text-muted">
              평가의 지표는 이미 나와 있습니다. 판정의 숫자와 빠진 정답 후보는 판정이 끝나면
              붙습니다.
            </span>
            {cancel}
          </div>
        </div>
      );
    }
    case "failed":
      return (
        <>
          <Alert tone="danger" title="LLM 판정을 끝내지 못했습니다" actions={again}>
            {judgeFailureSentence(judgment)}
          </Alert>
          {lockAlert()}
        </>
      );
    case "skipped": {
      const byExport = judgment.reason !== "judge_not_configured";
      return (
        <>
          <Alert tone="info" title="LLM 판정을 건너뛰었습니다" actions={byExport ? settings : null}>
            {judgmentSkippedSentence(judgment.reason, run.started_by.kind, base)}
          </Alert>
          {locked === (byExport ? "not_allowed" : "not_configured") ? null : lockAlert()}
        </>
      );
    }
    case "stopped":
      return (
        <>
          <div className={BOX}>
            <p className="text-body">{judgmentStoppedSentence(judgment.progress)}</p>
            <div className="flex flex-wrap items-center gap-3">
              {settings}
              {lock === null || lock === "not_configured" ? again : null}
            </div>
          </div>
          {locked === "not_allowed" ? null : lockAlert()}
        </>
      );
    case "cancelled":
      return (
        <>
          <div className={BOX}>
            <p className="text-body">{judgmentCancelledSentence(judgment.progress)}</p>
            <div>{again}</div>
          </div>
          {lockAlert()}
        </>
      );
    case "completed":
      return null;
  }
}
