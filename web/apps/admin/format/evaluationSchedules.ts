// 평가 일정과 "확인 필요"의 화면이 짓는 글과 주소(eval-screen 명세 "일정과 알림"과 "화면", 그려 둔 보드 sched, sched-new,
// pair-drop, eval, eval-round-failed, dash, 티켓 20). 서버의 값을 글로 바꾸기만 하고 요청하지 않는다. 떨어졌는지와 실패는
// 서버가 가리고, 화면은 두 지표 가운데 어느 것이 폭을 넘었는지만 다시 본다.

import type { EvaluationAttention, SchedulesToDelete } from "../api/evaluations/schedules";
import { scheduleWords } from "./backupSchedule";
import { pairHref } from "./evaluationPairs";
import { stageName } from "./evaluationRuns";
import { withInstrumentParticle, withObjectParticle } from "./korean";
import { count, monthDayTime } from "./time";

/** 일정 창의 "알리는 하락 폭"의 처음 값(서버의 기본값과 같다). */
export const DEFAULT_DROP_THRESHOLD = 0.02;

/** 하락 폭 칸의 값을 거절하는 말. */
export const THRESHOLD_INVALID = "0보다 크고 1 이하인 수를 소수 셋째 자리까지 적으세요.";

/** 기준 실행이 없을 때 폭의 설명이 예로 드는 적중률@5. */
const EXAMPLE_HIT_AT_5 = 0.915;

/** "매주 월요일 03:00에 평가합니다." 같은 풀이. 말로 풀 수 없는 표현식이면 null 이다. */
export function evaluationScheduleSentence(expression: string): string | null {
  return scheduleWords(expression, "평가합니다").sentence;
}

/** 일정의 때를 말한 글. 말로 풀 수 없으면 표현식 그대로이고 `raw` 가 참이다. */
export function scheduleTime(expression: string): { readonly text: string; readonly raw: boolean } {
  const { text, raw } = scheduleWords(expression, "평가합니다");
  return { text, raw };
}

/** 첫 화면의 "다음 일정" 칸이 시각 아래에 적는 되풀이. "매일", "매주 월요일"처럼 시각을 뺀다. */
export function scheduleCadence(expression: string): {
  readonly text: string;
  readonly raw: boolean;
} {
  const { text, raw } = scheduleTime(expression);
  return { text: raw ? text : text.replace(/ \d{2}:\d{2}$/, ""), raw };
}

/** 칸에 적은 하락 폭. 0보다 크고 1 이하이며 소수 셋째 자리까지가 아니면 null 이다. */
export function thresholdOf(text: string): number | null {
  const trimmed = text.trim();
  if (!/^(\d+(\.\d{0,3})?|\.\d{1,3})$/.test(trimmed)) {
    return null;
  }
  const value = Number(trimmed);
  return value > 0 && value <= 1 ? value : null;
}

/** 하락 폭 칸의 설명. 기준 실행의 적중률@5(없으면 예시의 수)로 예를 든다. */
export function thresholdHelp(threshold: number, baselineHitAt5: number | null): string {
  const lead = "적중률@5나 MRR이 기준 실행보다 이 폭 넘게 내려가면 대시보드와 이 화면에 알립니다.";
  const base = baselineHitAt5 ?? EXAMPLE_HIT_AT_5;
  // 천분의 일 단위의 정수로 빼 부동소수의 오차를 없앤다.
  const floor = (Math.round(base * 1000) - Math.round(threshold * 1000)) / 1000;
  const example = `폭이 ${String(threshold)}이고 기준 실행의 적중률@5가 ${base.toFixed(3)}이면, `;
  const outcome =
    floor > 0 ? `${floor.toFixed(3)}보다 낮아졌을 때 알립니다.` : "적중률@5로는 알리지 않습니다.";
  return `${lead} ${example}${outcome}`;
}

type Values = NonNullable<EvaluationAttention["drop"]>["hit_at_5"];

interface Metric {
  /** 주어로 쓸 때의 말("MRR이"). 영문 끝소리를 어림하는 조사 함수에 맡기지 않는다. */
  readonly subject: string;
  /** "도"를 붙인 말. */
  readonly also: string;
  readonly values: Values;
}

/** 폭을 넘어 내려갔는가. 꼭 폭만큼 내려간 것은 아니다(서버의 판정과 같게 부동소수의 오차를 없앤다). */
function exceeds({ baseline, current }: Values, threshold: number): boolean {
  return Math.round((baseline - current) * 1e9) > Math.round(threshold * 1e9);
}

/** 떨어짐을 말할 지표와 나머지 지표. 적중률@5가 폭을 넘었으면 그것이 앞이다. */
function metricsOf(drop: NonNullable<EvaluationAttention["drop"]>): readonly [Metric, Metric] {
  const hit: Metric = { subject: "적중률@5가", also: "적중률@5도", values: drop.hit_at_5 };
  const mrr: Metric = { subject: "MRR이", also: "MRR도", values: drop.mrr };
  return exceeds(drop.hit_at_5, drop.drop_threshold) ? [hit, mrr] : [mrr, hit];
}

/** "0.854에서 0.805로". */
function change({ baseline, current }: Values): string {
  return `${baseline.toFixed(3)}에서 ${withInstrumentParticle(current.toFixed(3))}`;
}

function amount({ baseline, current }: Values): string {
  return (baseline - current).toFixed(3);
}

function dropTitle(drop: NonNullable<EvaluationAttention["drop"]>): string {
  const [first] = metricsOf(drop);
  return `${first.subject} 기준 실행보다 ${amount(first.values)} 떨어졌습니다`;
}

/** "확인 필요" 한 줄의 제목. */
export function attentionTitle(item: EvaluationAttention): string {
  const owner = `${item.evaluation_set_name}의`;
  return item.drop === null ? `${owner} 평가가 실패했습니다` : `${owner} ${dropTitle(item.drop)}`;
}

/** 시작 요청의 확인에 걸려 한 건도 돌지 않은 회차의 말. */
const NOT_STARTED: Readonly<Record<string, string>> = {
  evaluation_set_empty: "평가 세트에 질의가 없어",
  knowledge_base_not_indexed: "색인된 버전이 없어",
  reranker_not_installed: "리랭커 서버가 없어",
};

/** 도중에 멈춘 까닭의 말. */
const STOPPED_BY: Readonly<Record<string, string>> = {
  embedding_unavailable: "임베딩 서버가 답하지 않아",
  reranker_unavailable: "리랭커 서버가 답하지 않아",
  reranker_rejected: "리랭커 서버가 요청을 거절해",
  search_copy_unavailable: "검색에 쓰는 Qdrant를 쓸 수 없어",
  worker_lost: "작업자가 멈춰",
  index_version_changed: "도는 사이에 색인 버전이 바뀌어",
  evaluation_settings_changed: "도는 사이에 검색 설정이 바뀌어",
  restore_cancelled: "백업 파일로 복원하면서 닫혀",
};

function failureSentence({ code, progress }: NonNullable<EvaluationAttention["failure"]>): string {
  const unstarted = NOT_STARTED[code];
  if (unstarted !== undefined) {
    return `${unstarted} 시작하지 못했습니다.`;
  }
  const why = STOPPED_BY[code] ?? `오류(${code})가 나서`;
  const where =
    progress.total === 0 ? "" : ` ${count(progress.total)}건 중 ${count(progress.measured)}건에서`;
  return `${why}${where} 멈췄습니다.`;
}

/** "확인 필요"가 서는 곳. 대시보드와 검색 평가 화면의 떨어짐 문장이 다르다(보드 dash, eval). */
export type AttentionPlace = "dashboard" | "evaluations";

/** "확인 필요" 한 줄의 본문. 대시보드의 떨어짐은 두 값까지만 적는다. 실패는 두 곳이 같다. */
export function attentionBody(item: EvaluationAttention, place: AttentionPlace): string {
  const at = monthDayTime(item.started_at ?? item.requested_at);
  const lead = `${item.knowledge_base_name} 지식베이스에서 ${at}에 일정으로 돌린 평가입니다.`;
  if (item.drop !== null) {
    const [first] = metricsOf(item.drop);
    const fell = `${first.subject} ${change(first.values)} 내려갔`;
    const rest =
      place === "evaluations"
        ? `고, 이 일정이 정한 폭 ${withObjectParticle(String(item.drop.drop_threshold))} 넘었습니다. ${stageName(item.drop.stage)}로 견줬습니다.`
        : "습니다.";
    return `${lead} ${fell}${rest}`;
  }
  const failed = item.failure === null ? "" : ` ${failureSentence(item.failure)}`;
  return `${lead}${failed} 다음 회차가 끝까지 돌면 이 표시가 사라집니다.`;
}

/** "확인 필요" 한 줄이 가는 곳. 떨어짐은 짝의 화면이고 실패는 그 실행의 화면이다. */
export function attentionLink(item: EvaluationAttention): {
  readonly text: string;
  readonly href: string;
} {
  return item.drop === null
    ? { text: "자세히 보기", href: `/evaluations/runs/${item.run_id}` }
    : { text: "결과 보기", href: pairHref(item.evaluation_set_id, item.knowledge_base_id) };
}

/**
 * 합친 뒤 단계로 견준 까닭을 적는 말. 그 실행이 리랭크를 재지 않았으면 일정이나 회차이고, 쟀으면 기준 실행이다. 그 실행을
 * 읽지 못했으면 null 이다. 지금의 일정은 그 회차 뒤에 고쳤을 수 있어 까닭을 가리지 못한다.
 */
function whyNotReranked({
  run,
  schedule,
}: {
  readonly run: { readonly rerank: boolean } | undefined;
  readonly schedule: { readonly rerank: boolean } | null;
}): string | null {
  if (run === undefined) {
    return null;
  }
  if (run.rerank) {
    return "기준 실행이";
  }
  // 그 회차 뒤에 일정을 리랭크까지 재게 고쳤으면 "이 일정"이 아니라 그 회차의 이야기다.
  return schedule?.rerank === true ? "이 회차는" : "이 일정은";
}

/**
 * 떨어진 짝의 화면 위에 서는 알림. `measured` 는 떨어진 실행(읽은 줄에 없으면 undefined)과 지금의 일정이다. 떨어짐 항목이
 * 아니면 null 이다.
 */
export function dropAlert(
  item: EvaluationAttention,
  measured: Parameters<typeof whyNotReranked>[0],
): { readonly title: string; readonly body: string } | null {
  const { drop } = item;
  if (drop === null) {
    return null;
  }
  const [first, other] = metricsOf(drop);
  let stage = `${stageName(drop.stage)}로 견줬습니다.`;
  const why = drop.stage === "rerank" ? null : whyNotReranked(measured);
  if (why !== null) {
    stage = `${why} 리랭크를 재지 않아 ${stage}`;
  }
  const sentences = [
    `${change(first.values)} 내려가 이 일정이 정한 폭 ${withObjectParticle(String(drop.drop_threshold))} 넘었습니다.`,
    ...(Number(amount(other.values)) > 0
      ? [`${other.also} ${change(other.values)} ${amount(other.values)} 내려갔습니다.`]
      : []),
    stage,
    "다음 회차가 회복하거나 기준을 새로 정하면 이 표시가 사라집니다.",
  ];
  return { title: dropTitle(drop), body: sentences.join(" ") };
}

/** 삭제 창의 "함께 삭제되는 일정" 칸. 하나면 그 때를 적고 여럿이면 수만 적는다. */
export function schedulesToDeleteText({ count: total, schedule }: SchedulesToDelete): string {
  const counted = `${count(total)}건`;
  return total === 1 && schedule !== null ? `${counted}, ${scheduleTime(schedule).text}` : counted;
}
