// 끝난 평가의 결과 화면이 짓는 글(eval-screen 명세 "화면"의 "결과", 그려 둔 보드 run, run-miss, run-noeval, run-all, run-settings,
// 티켓 14). 단계와 떨어진 곳의 이름, 순위의 글, 머리 문장, 기준과 견준 문장이다. 서버의 값을 글로 바꾸기만 하고 요청하지 않는다.

import type {
  EvaluationRun,
  MissCause,
  RunOutcome,
  RunStarter,
  StageMetrics,
} from "../api/evaluations/runs";
import { roughDuration } from "./evaluationRuns";
import { withInstrumentParticle, withSubjectParticle } from "./korean";
import { describeSchedule } from "./schedule";
import { count, monthDayTime } from "./time";

/** 검색 흐름의 차례대로 늘어놓은 단계. `min_score` 는 리랭크 뒤 위쪽 10개를 최소 점수로 거른 참고 값이다. */
export const STAGES = ["vector", "keyword", "fused", "rerank", "min_score"] as const;
export type Stage = (typeof STAGES)[number];

export const STAGE_LABEL: Record<Stage, string> = {
  vector: "벡터 검색",
  keyword: "키워드 검색",
  fused: "합친 뒤",
  rerank: "리랭크 뒤",
  min_score: "최소 점수로 거른 뒤",
};

/** 순위를 재는 단계. 참고 단계는 줄마다의 순위가 없다. */
export type MeasuredStage = Exclude<Stage, "min_score">;

/** 지표와 놓친 질의를 내는 마지막 단계. 참고 단계는 마지막 단계가 아니다. */
export function finalStage(rerank: boolean): "rerank" | "fused" {
  return rerank ? "rerank" : "fused";
}

export const MISS_CAUSE_LABEL: Record<MissCause, string> = {
  no_matching_chunk: "맞는 조각이 없음",
  not_in_candidates: "후보에 들지 못함",
  lost_in_fusion: "합칠 때 밀림",
  lost_in_rerank: "리랭크에서 밀림",
};

export function isMissCause(value: string): value is MissCause {
  return Object.hasOwn(MISS_CAUSE_LABEL, value);
}

/** 그 실행에 있을 수 있는 떨어진 곳. 리랭크를 재지 않은 실행에는 리랭크에서 밀림이 없다. */
export function missCauses(rerank: boolean): readonly MissCause[] {
  const causes: readonly MissCause[] = ["no_matching_chunk", "not_in_candidates", "lost_in_fusion"];
  return rerank ? [...causes, "lost_in_rerank"] : causes;
}

/** 떨어진 곳 아래에 적는 설명. "합칠 때 밀림" 은 리랭크를 쟀는지에 따라 뜻이 다르다. */
export function missCauseDescription(cause: MissCause, rerank: boolean): string {
  switch (cause) {
    case "no_matching_chunk":
      return "기대 근거가 어느 조각에도 온전히 들지 않았습니다";
    case "not_in_candidates":
      return "벡터 후보에도 키워드 후보에도 없었습니다";
    case "lost_in_fusion":
      return rerank ? "합친 순위가 낮아 리랭커에 들지 못했습니다" : "합친 순위가 10위 밖이었습니다";
    case "lost_in_rerank":
      return "리랭커까지 갔지만 위쪽 10개 안에 들지 못했습니다";
  }
}

/** 기대 근거가 든 조각의 순위. 위쪽 10개에 없으면 null 로 온다. */
export function rankText(rank: number | null): string {
  return rank === null ? "10위 밖" : `${count(rank)}위`;
}

/** 지표를 낸 질의 가운데 위쪽 10개에 기대 근거가 없는 수. 평가할 수 없는 질의는 지표에 들지 않는다. */
export function missedCount(metrics: StageMetrics): number {
  return Math.round(metrics.queries * (1 - metrics.hit_at_10));
}

/** 놓친 질의의 수. */
export function missedTotal(run: EvaluationRun): number {
  return Object.values(run.missed_by_cause).reduce((sum, found) => sum + found, 0);
}

/** 지표를 낸 질의의 수(마지막 단계). 평가할 수 없는 질의는 들지 않는다. */
export function countedQueries(run: EvaluationRun): number {
  return run.metrics?.stages[finalStage(run.rerank)]?.queries ?? 0;
}

export function isRunOutcome(value: string): value is RunOutcome {
  return value === "found" || value === "missed" || value === "unevaluable";
}

/** "시작한 것" 칸. 일정이면 그때의 때를 적는다. */
export function starterText({ kind, name }: RunStarter): string {
  if (kind === "schedule") {
    return `일정, ${describeSchedule(name)?.text ?? name}`;
  }
  return kind === "token" ? `토큰 ${name}` : name;
}

/** 머리 문장에서 누가 시작했는지. */
function startedBy({ kind, name }: RunStarter): string {
  if (kind === "schedule") {
    return `일정(${describeSchedule(name)?.text ?? name})에 따라`;
  }
  const subject = withSubjectParticle(name);
  return kind === "token" ? `토큰 ${subject}` : subject;
}

/** 결과 화면 머리의 문장. 언제 누가 시작해 얼마나 걸렸고 몇 건으로 계산했는지다. */
export function headerSentence(run: EvaluationRun): string {
  const base = run.knowledge_base_name ?? "지식베이스";
  const started = run.started_at ?? run.requested_at;
  const took =
    run.started_at === null || run.finished_at === null
      ? "시작했습니다"
      : `시작해 ${roughDuration(Math.max(0, Math.round((new Date(run.finished_at).getTime() - new Date(run.started_at).getTime()) / 1000)))} 걸렸습니다`;
  const total = run.progress.total;
  const counted = countedQueries(run);
  return `${base} 지식베이스에서 ${monthDayTime(started)}에 ${startedBy(run.started_by)} ${took}. 질의 ${count(total)}건 가운데 ${count(counted)}건으로 계산했습니다.`;
}

/** 요약의 큰 숫자 아래에 적는 문장들. 기준과 무엇을 어떻게 견줬는지다. */
export function comparisonNote(run: EvaluationRun): readonly string[] {
  if (run.is_baseline) {
    return ["이 평가가 기준 실행입니다. 뒤의 평가를 이 값과 견줍니다."];
  }
  const comparison = run.baseline_comparison;
  if (comparison === null) {
    return ["기준 실행이 없습니다. 기준을 정하면 오르내림이 보입니다."];
  }
  if (comparison.common_query_count === 0) {
    return ["기준 실행과 함께 든 질의가 없습니다. 기준을 새로 정하세요."];
  }
  const when =
    comparison.baseline_started_at === null
      ? ""
      : `(${monthDayTime(comparison.baseline_started_at)})`;
  const common = `기준 실행${when}과 함께 든 질의 ${count(comparison.common_query_count)}건으로 견준 차이입니다.`;
  const sentences = comparison.baseline_measured_stages.includes(finalStage(run.rerank))
    ? [`화살표는 ${common}`]
    : ["기준 실행은 합친 뒤까지만 쟀습니다.", `단계 표의 화살표는 ${common}`];
  const change = comparison.evaluation_set_change;
  if (change !== null) {
    const after = change.since === "baseline" ? "기준 실행 뒤에" : "이 평가 뒤에";
    const at = change.modified_at === null ? "" : `(${monthDayTime(change.modified_at)})`;
    sentences.push(`${after} 평가 세트가 수정되어${at} 그대로 견주기는 어렵습니다.`);
  }
  return sentences;
}

/** 기준을 바꾸기 전에 되묻는 문장. */
export function baselineChangeSentence(fromIso: string, toIso: string): string {
  return `기준 실행을 ${monthDayTime(fromIso)}에서 ${withInstrumentParticle(monthDayTime(toIso))} 바꿉니다. 오르내림과 떨어짐을 새 기준과 견줍니다.`;
}
