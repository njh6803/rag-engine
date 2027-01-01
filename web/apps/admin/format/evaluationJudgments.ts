// LLM 관련성 판정의 화면이 짓는 글(eval-screen 명세 "화면"의 "LLM 판정과 빠진 정답 후보"와 "LLM 관련성 판정", 그려 둔 보드
// judge-locked, judge-nokey, judge-confirm, judge-going, judge-failed, judge-skipped, judged, start-locked, sched-new, 티켓
// 24). 서버의 값을 글로 바꾸기만 하고 요청하지 않는다. 그림이 없는 판정 대기, 멈춤, 취소됨의 문장은 명세의 것이다.

import type { EvaluationRun } from "../api/evaluations/runs";
import { count, monthDayTime } from "./time";

type Judgment = EvaluationRun["judgment"];
export type JudgmentStatus = Judgment["status"];
/** 판정의 진행. 분자는 판정값이 선 조각의 수, 분모는 판정할 조각의 수다. */
export type JudgmentProgress = Judgment["progress"];

/** 질의마다 판정하는 조각의 수(서버의 `JUDGED_RANKS`). 건수의 "많아야"가 이 수를 곱한다. */
export const JUDGED_RANKS = 10;

/** 판정 대기의 문장. */
export const JUDGMENT_WAITING = "판정을 기다립니다. 앞의 평가나 판정이 끝나면 시작합니다.";

/** 아직 끝나지 않은 판정의 상태인가. */
export function isActiveJudgment(status: JudgmentStatus): boolean {
  return status === "queued" || status === "running";
}

/** 결과 화면에서 판정을 걸 수 있는 실행인가. 끝난 평가이고 판정이 아직 안 끝났거나 이미 끝난 것이 아니다. */
export function canJudge(run: EvaluationRun): boolean {
  const { status } = run.judgment;
  return run.status === "completed" && !isActiveJudgment(status) && status !== "completed";
}

/**
 * 판정을 걸지 못하게 하는 까닭. 값을 읽는 중이면 `reading`, 읽다가 실패해 모르면 `unread`, 걸 수 있으면 null 이다. 서버가 보는
 * 차례처럼 지식베이스의 허용이 먼저고 판정기 설정이 뒤다.
 */
export type JudgeLock = "reading" | "unread" | "not_allowed" | "not_configured" | null;

/** 읽는 중으로 남은 것이 읽기의 실패 때문이면 `unread` 다. `failure` 는 읽기 훅의 실패이고 없으면 null 이다. */
export function lockAfterRead(lock: JudgeLock, failure: unknown): JudgeLock {
  return lock === "reading" && failure !== null ? "unread" : lock;
}

export function judgeLockOf(allowed: boolean | null, configured: boolean | null): JudgeLock {
  if (allowed === false) {
    return "not_allowed";
  }
  if (allowed === null || configured === null) {
    return "reading";
  }
  return configured ? null : "not_configured";
}

/** 결과 화면에서 단추가 잠긴 까닭의 알림. */
export function lockNotice(
  lock: "unread" | "not_allowed" | "not_configured",
  knowledgeBaseName: string,
): { readonly title: string; readonly body: string } {
  if (lock === "unread") {
    return {
      title: "판정을 걸 수 있는지 읽지 못했습니다",
      body: "지식베이스의 허용이나 판정기 설정을 읽지 못해 판정 단추를 잠갔습니다. 잠시 뒤 다시 읽습니다.",
    };
  }
  return lock === "not_allowed"
    ? {
        title: `${knowledgeBaseName} 지식베이스는 LLM으로 내보내기를 허용하지 않습니다`,
        body: "판정하려면 질의와 조각의 글을 설치 밖의 LLM으로 보내야 합니다. 지식베이스 설정에서 허용을 켜면 판정할 수 있습니다.",
      }
    : {
        title: "이 설치에는 판정기가 설정되지 않았습니다",
        body: "LLM 판정에 쓸 모델과 API 키는 설치의 설정 파일이 정합니다. 설정한 뒤 서버와 작업자를 다시 띄우면 판정할 수 있습니다.",
      };
}

/** 확인 창의 "보내는 건수". 그 실행이 잰 질의의 수(평가할 수 없음을 뺀 것)를 받는다. */
export function judgeConfirmCount(measuredQueries: number): string {
  return `많아야 ${count(measuredQueries * JUDGED_RANKS)}건(질의 ${count(measuredQueries)}건에 ${String(JUDGED_RANKS)}건씩)`;
}

/** 판정 칸이 놓인 자리. `schedule_on` 은 일정 창에서 칸이 켜져 있는 것이다. */
export type JudgeSlot = "start" | "schedule" | "schedule_on";

/**
 * 시작 창과 일정 창의 "끝나면 LLM으로 판정하기" 아래 도움말. 잠긴 까닭이 있는데 일정 창의 칸이 켜져 있으면 저장해 둔 판정이다.
 * 끌 수 있으므로 "고를 수 없다"고 적지 않는다.
 */
export function judgeCheckboxHelp(
  slot: JudgeSlot,
  lock: JudgeLock,
  knowledgeBaseName: string,
  queryCount: number,
): string {
  if (lock === "unread") {
    return slot === "schedule_on"
      ? "판정을 걸 수 있는지 읽지 못했습니다."
      : "판정을 걸 수 있는지 읽지 못해 고를 수 없습니다.";
  }
  const blocked =
    lock === "not_allowed"
      ? `${knowledgeBaseName} 지식베이스가 LLM으로 내보내기를 허용하지 않아`
      : lock === "not_configured"
        ? "이 설치에는 판정기가 설정되지 않아"
        : null;
  if (blocked !== null) {
    return slot === "schedule_on"
      ? `${blocked} 회차마다 판정을 건너뜁니다.`
      : `${blocked} 고를 수 없습니다.`;
  }
  const amount = `많아야 ${count(queryCount * JUDGED_RANKS)}건의 질의와 조각의 글이 설치 밖의 LLM으로 나갑니다.`;
  return slot === "start"
    ? `위쪽 ${String(JUDGED_RANKS)}개 조각이 질의와 관련 있는지 LLM이 봅니다. 켜면 ${amount}`
    : `켜면 회차마다 ${amount}`;
}

function judgedOf({ measured, total }: JudgmentProgress): string {
  return `${count(total)}건 중 ${count(measured)}건을 판정했고, 받은 판정은 남아 있습니다.`;
}

export function judgmentStoppedSentence(progress: JudgmentProgress): string {
  return `LLM으로 내보내기 허용이 꺼져 판정을 멈췄습니다. ${judgedOf(progress)}`;
}

export function judgmentCancelledSentence(progress: JudgmentProgress): string {
  return `판정을 취소했습니다. ${judgedOf(progress)}`;
}

/** 건너뛴 판정의 본문. `starter` 는 평가를 시작한 것의 갈래다. */
export function judgmentSkippedSentence(
  reason: Judgment["reason"],
  starter: EvaluationRun["started_by"]["kind"],
  knowledgeBaseName: string,
): string {
  const planned =
    starter === "schedule"
      ? "일정은 판정까지 하도록 정해져 있지만"
      : "평가를 시작할 때 판정까지 걸었지만";
  const why =
    reason === "judge_not_configured"
      ? "판정기가 설정되어 있지 않았습니다"
      : `${knowledgeBaseName} 지식베이스의 LLM으로 내보내기 허용이 꺼져 있었습니다`;
  return `${planned}, 평가가 끝났을 때 ${why}. 평가의 지표는 그대로입니다.`;
}

const FAILURE_KEPT = "평가의 지표는 그대로이고, 판정의 숫자와 빠진 정답 후보는 내지 않았습니다.";

function failureCause(judgment: Judgment): string {
  switch (judgment.reason) {
    case "judge_unavailable":
      return "LLM이 답하지 않았습니다.";
    case "judge_rejected":
      if (judgment.failure_category === "authentication") {
        return "LLM이 요청을 거절했습니다(인증 실패).";
      }
      return judgment.failure_category === "usage_limit"
        ? "LLM이 요청을 거절했습니다(사용 한도 초과)."
        : "LLM이 요청을 거절했습니다.";
    case "judge_not_configured":
      return "판정기가 설정되어 있지 않습니다.";
    case "evaluation_settings_changed":
      return "판정기의 모델이나 지시문의 버전 번호가 판정을 걸 때와 다릅니다.";
    case "worker_lost":
      return "작업자가 멈춰 판정을 마치지 못했습니다.";
    case "restore_cancelled":
      return "백업 파일로 복원하면서 판정이 닫혔습니다.";
    default:
      return `오류로 멈췄습니다(오류 코드 ${judgment.reason ?? "없음"}). 서버 로그를 확인하세요.`;
  }
}

/** 실패한 판정의 본문. 앞 문장은 까닭마다 다르고 뒤 문장은 늘 같다. */
export function judgeFailureSentence(judgment: Judgment): string {
  return `${failureCause(judgment)} ${FAILURE_KEPT}`;
}

/** 참고 숫자 하나. 값이 없으면 0%가 아니라 까닭을 적는다. */
export interface ReferenceNumber {
  readonly value: string | null;
  readonly reason: string | null;
}

const NOTHING_JUDGED = "판정한 조각이 없습니다";

export function relevantText(judgment: Judgment): ReferenceNumber {
  return judgment.relevant_rate === null
    ? { value: null, reason: NOTHING_JUDGED }
    : { value: judgment.relevant_rate.toFixed(3), reason: null };
}

/** "기대 근거와 같은 판단". 관련 비율까지 비었으면 판정한 조각이 없는 것이다. */
export function agreementText(judgment: Judgment): ReferenceNumber {
  if (judgment.agreement_rate !== null) {
    return { value: judgment.agreement_rate.toFixed(3), reason: null };
  }
  return {
    value: null,
    reason:
      judgment.relevant_rate === null
        ? NOTHING_JUDGED
        : "판정한 조각 가운데 기대 근거에 닿은 것이 없습니다",
  };
}

/** 짝 화면의 일정 상자와 진행 화면의 조건이 적는, 판정을 걸어 두었는지. */
export function judgeToggleText(judge: boolean): string {
  return judge ? "끝나면 판정" : "하지 않음";
}

function judgmentStateText(judgment: Judgment): string {
  switch (judgment.status) {
    case "none":
      return "";
    case "queued":
      return "판정 대기";
    case "running":
      return "판정 중";
    case "completed": {
      const details = [
        ...(judgment.model === null ? [] : [judgment.model]),
        ...(judgment.finished_at === null ? [] : [monthDayTime(judgment.finished_at)]),
      ];
      return details.length === 0 ? "판정 끝남" : `판정 끝남(${details.join(", ")})`;
    }
    case "failed":
      return "판정 실패";
    case "skipped":
      return `건너뜀(${judgment.reason === "judge_not_configured" ? "판정기가 설정되어 있지 않음" : "지식베이스가 허용하지 않음"})`;
    case "stopped":
      return "판정 멈춤";
    case "cancelled":
      return "판정 취소됨";
  }
}

/** "그때의 설정" 탭의 LLM 판정 줄. 걸어 두었는지와 어떻게 됐는지를 함께 적는다. */
export function judgeSettingText({
  judge,
  judgment,
}: {
  readonly judge: boolean;
  readonly judgment: Judgment;
}): string {
  if (judgment.status === "none") {
    return judge ? "걸어 둠" : "걸지 않음";
  }
  const state = judgmentStateText(judgment);
  return judge ? `걸어 둠, ${state}` : `나중에 걸어 ${state}`;
}
