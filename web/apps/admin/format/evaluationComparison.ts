// 두 실행 비교 화면이 짓는 글과 주소(eval-screen 명세 "비교", "화면", 그려 둔 보드 compare, 티켓 16). 서버의 값을 글로 바꾸기만
// 하고 요청하지 않는다.

import type {
  ComparedRun,
  Comparison,
  ComparisonStage,
  ConditionDifference,
  RankedQuery,
} from "../api/evaluations/runs";
import { rankText, STAGES } from "./evaluationResults";
import { runTime } from "./evaluationPairs";
import { minScoreText, strategyLabel } from "./knowledgeBases";
import { withCompanionParticle, withTopicParticle } from "./korean";
import { count, monthDayTime } from "./time";

/** 순위가 바뀐 질의의 갈래. 화면의 탭 차례다. */
export const CHANGES = [
  "newly_missed",
  "newly_found",
  "moved_down",
  "moved_up",
  "unchanged",
] as const;
export type Change = (typeof CHANGES)[number];

export const CHANGE_LABEL: Record<Change, string> = {
  newly_missed: "새로 놓침",
  newly_found: "새로 찾음",
  moved_down: "내려감",
  moved_up: "올라감",
  unchanged: "그대로",
};

export function isChange(value: string): value is Change {
  const known: readonly string[] = CHANGES;
  return known.includes(value);
}

export function isComparisonStage(value: string): value is ComparisonStage {
  const known: readonly string[] = STAGES;
  return known.includes(value);
}

/** 순위를 견주는 문장의 "몇 위" 앞 말. */
const AFTER_STAGE: Record<ComparisonStage, string> = {
  vector: "벡터 검색에서",
  keyword: "키워드 검색에서",
  fused: "합친 뒤에",
  rerank: "리랭크 뒤에",
  min_score: "최소 점수로 거른 뒤에",
};

export function rankSentence(stage: string): string {
  const after = isComparisonStage(stage) ? AFTER_STAGE[stage] : stage;
  return `기대 근거가 든 조각이 ${after} 몇 위였는지 견줍니다.`;
}

/** 주소의 실행과 단계와 갈래. 견줄 수 없는 주소면 `runs` 가 null 이다. */
export interface CompareAddress {
  readonly runs: { readonly left: string; readonly right: string } | null;
  readonly stage: ComparisonStage | null;
  readonly change: Change;
}

export function compareAddress(url: URL, isId: (value: string) => boolean): CompareAddress {
  const params = url.searchParams;
  // 서버는 식별자를 소문자로 낸다. 주소에 대문자로 적혀 있어도 응답의 값과 같은 것으로 견준다.
  const left = (params.get("left") ?? "").toLowerCase();
  const right = (params.get("right") ?? "").toLowerCase();
  const stage = params.get("stage") ?? "";
  const change = params.get("changes") ?? "";
  return {
    runs: isId(left) && isId(right) ? { left, right } : null,
    stage: isComparisonStage(stage) ? stage : null,
    change: isChange(change) ? change : "newly_missed",
  };
}

/** 고른 것을 실은 주소의 새 질의 인자. 고르지 않은 단계와 첫 갈래는 뺀다. */
export function compareSearch(current: URLSearchParams, address: CompareAddress): URLSearchParams {
  const params = new URLSearchParams(current);
  if (address.runs !== null) {
    params.set("left", address.runs.left);
    params.set("right", address.runs.right);
  }
  const values: ReadonlyArray<readonly [string, string | null]> = [
    ["stage", address.stage],
    ["changes", address.change === "newly_missed" ? null : address.change],
  ];
  for (const [name, value] of values) {
    if (value === null) {
      params.delete(name);
    } else {
      params.set(name, value);
    }
  }
  return params;
}

/** 표의 열 이름. 지식베이스가 다르면 함께 적고, 기준 실행이면 "기준"을 붙인다. */
export function runColumn(run: ComparedRun, other: ComparedRun): string {
  const time = monthDayTime(runTime(run));
  const base =
    run.knowledge_base_id === other.knowledge_base_id
      ? ""
      : `, ${run.knowledge_base_name ?? "지식베이스"}`;
  return `${time}${base}${run.is_baseline ? " 기준" : ""}`;
}

/** 고르는 칸의 선택지. */
export function runOption(run: {
  readonly started_at: string | null;
  readonly requested_at: string;
  readonly knowledge_base_name: string | null;
  readonly is_baseline: boolean;
}): string {
  const found = `${monthDayTime(runTime(run))}, ${run.knowledge_base_name ?? "지식베이스"}`;
  return run.is_baseline ? `${found} (기준 실행)` : found;
}

/** 머리의 문장. 함께 든 질의의 수와 뺀 질의의 수다. */
export function countSentences(counts: Comparison["query_counts"]): string {
  const sentences = [
    counts.common === 0
      ? "둘에 함께 든 질의가 없습니다."
      : `둘에 함께 든 질의 ${count(counts.common)}건으로 견줍니다.`,
  ];
  const sides = [
    ...(counts.right_only === 0 ? [] : [`오른쪽에만 든 질의 ${count(counts.right_only)}건`]),
    ...(counts.left_only === 0 ? [] : [`왼쪽에만 든 질의 ${count(counts.left_only)}건`]),
  ];
  const [first, second] = sides;
  if (first !== undefined) {
    const found = second === undefined ? first : `${withCompanionParticle(first)} ${second}`;
    sentences.push(`${found}은 뺐습니다.`);
  }
  if (counts.unevaluable > 0) {
    sentences.push(`어느 한쪽에서 평가할 수 없는 질의 ${count(counts.unevaluable)}건도 뺐습니다.`);
  }
  return sentences.join(" ");
}

/** 조건의 이름. 모르는 조건(뒤에 늘 수 있다)은 서버의 이름을 쓴다. */
const CONDITION_LABEL: Readonly<Record<string, string>> = {
  knowledge_base: "지식베이스",
  index_version: "색인 버전",
  chunking: "청킹",
  embedding_model: "임베딩 모델",
  reranker: "리랭커",
  min_score: "최소 점수",
  candidates: "검색 후보 수",
  rerank_measured: "잰 곳",
  evaluation_set: "평가 세트",
};

const CHUNKING_LABEL: Readonly<Record<string, string>> = {
  strategy: "청킹 전략",
  max_tokens: "청킹의 조각 크기",
  overlap_tokens: "청킹의 겹침",
};

export function conditionLabel({ condition, field }: ConditionDifference): string {
  if (condition === "chunking" && field !== null) {
    return CHUNKING_LABEL[field] ?? `청킹의 ${field}`;
  }
  if (condition === "reranker" && field !== null) {
    return field === "model" ? "리랭커 모델" : "리랭커 사용";
  }
  return CONDITION_LABEL[condition] ?? condition;
}

/** 조건 표의 값. 평가 세트는 지문으로만 가려 그 실행의 이름, 질의 수, 수정한 때를 적는다. */
export function conditionValue(
  { condition, field }: ConditionDifference,
  value: ConditionDifference["left"],
  run: ComparedRun,
): string {
  if (condition === "evaluation_set") {
    const parts = [run.evaluation_set_name ?? "평가 세트", `질의 ${count(run.query_count)}건`];
    if (run.evaluation_set_modified_at !== null) {
      parts.push(`${monthDayTime(run.evaluation_set_modified_at)}에 수정`);
    }
    return parts.join(", ");
  }
  if (value === null) {
    return "없음";
  }
  if (typeof value === "boolean") {
    if (condition === "rerank_measured") {
      return value ? "리랭크 뒤까지" : "합친 뒤까지";
    }
    return value ? "씀" : "안 씀";
  }
  if (condition === "min_score" && typeof value === "number") {
    return minScoreText(value);
  }
  if (condition === "chunking" && field === "strategy") {
    return strategyLabel(String(value));
  }
  if (condition === "chunking" && (field === "max_tokens" || field === "overlap_tokens")) {
    return `${String(value)}토큰`;
  }
  return String(value);
}

/** 같은 조건의 이름을 늘어놓은 문장. 같은 것이 없으면 null 이다. */
export function sameSentence(conditions: readonly string[]): string | null {
  const names = conditions.map((condition) => CONDITION_LABEL[condition] ?? condition);
  const last = names.at(-1);
  if (last === undefined) {
    return null;
  }
  return `${[...names.slice(0, -1), withTopicParticle(last)].join(", ")} 같습니다.`;
}

/** 순위의 차이를 적은 칸. `direction` 은 화살표와 색을 정한다. */
export function rankChange(
  change: Change,
  { left_rank: left, right_rank: right }: RankedQuery,
): { readonly direction: "up" | "down" | "same"; readonly text: string } {
  if (change === "newly_missed") {
    return { direction: "down", text: CHANGE_LABEL.newly_missed };
  }
  if (change === "newly_found") {
    return { direction: "up", text: CHANGE_LABEL.newly_found };
  }
  if (change === "unchanged" || left === null || right === null) {
    return { direction: "same", text: CHANGE_LABEL.unchanged };
  }
  return right > left
    ? { direction: "down", text: `${rankText(right - left)} 내림` }
    : { direction: "up", text: `${rankText(left - right)} 오름` };
}
