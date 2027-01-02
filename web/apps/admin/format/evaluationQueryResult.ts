// 질의 하나의 화면(eval-screen 명세 "화면"의 "결과", 그려 둔 보드 miss, miss-piece, miss-side, miss-m, miss-m-piece, 티켓 15)이
// 조각을 늘어놓는 규칙과 짓는 글이다. 순위는 위쪽 10개 안이면 그대로, 밖이면 "10위 밖"으로 보인다. 요청은 하지 않는다.

import type { RunHit, RunQuery } from "../api/evaluations/runs";
import { STYLE_LABEL } from "./evaluations";
import { finalStage, type MeasuredStage, rankText, STAGE_LABEL } from "./evaluationResults";

/** 화면이 보이는 위쪽의 수. */
export const TOP = 10;

/** 그 실행이 순위를 잰 단계. 검색 흐름의 차례다. */
export function measuredStages(rerank: boolean): readonly MeasuredStage[] {
  return rerank ? ["vector", "keyword", "fused", "rerank"] : ["vector", "keyword", "fused"];
}

/** 그 단계의 위쪽 10개 안의 순위. 후보에 들지 못했거나 10위 밖이면 null 이다. */
export function rankIn(hit: RunHit, stage: MeasuredStage): number | null {
  const rank = hit.stages[stage]?.rank;
  return rank === undefined || rank > TOP ? null : rank;
}

/** 실제 순위(10위 밖 포함). 후보에 들지 못했으면 맨 뒤로 친다. */
function placeOf(hit: RunHit, stage: MeasuredStage): number {
  return hit.stages[stage]?.rank ?? Number.MAX_SAFE_INTEGER;
}

/** 그 단계의 위쪽 10개 조각을 순위의 차례로. */
export function stageTop(hits: readonly RunHit[], stage: MeasuredStage): readonly RunHit[] {
  return hits
    .filter((hit) => rankIn(hit, stage) !== null)
    .sort((left, right) => placeOf(left, stage) - placeOf(right, stage));
}

/** 기대 근거에 닿은 조각인지. */
export function isEvidenceHit(hit: RunHit): boolean {
  return hit.matched_evidence.length > 0;
}

/** 그 단계에서 기대 근거가 든 조각의 가장 높은 순위. 위쪽 10개에 없으면 null 이다. */
export function evidenceRank(hits: readonly RunHit[], stage: MeasuredStage): number | null {
  const ranks = hits
    .filter(isEvidenceHit)
    .map((hit) => rankIn(hit, stage))
    .filter((rank) => rank !== null);
  return ranks.length === 0 ? null : Math.min(...ranks);
}

/** 맞는 조각이 색인에 없는 질의인지. 순위 자리의 문장이 달라진다. */
export function hasNoMatchingChunk(query: RunQuery): boolean {
  return query.miss_cause === "no_matching_chunk";
}

/** 단계의 머리에 적는 기대 근거의 자리. */
export function evidencePlaceText(
  query: RunQuery,
  hits: readonly RunHit[],
  stage: MeasuredStage,
): string {
  if (hasNoMatchingChunk(query)) {
    return "맞는 조각 없음";
  }
  return `기대 근거 ${rankText(evidenceRank(hits, stage))}`;
}

/**
 * 조각별 보기의 줄. 기대 근거가 든 조각이 맨 위이고 그 아래는 `order` 단계의 위쪽 10개다. `others` 는 그 밖에 다른 단계에만
 * 있던 조각이다.
 */
export function pieceRows(
  hits: readonly RunHit[],
  order: MeasuredStage,
): { readonly rows: readonly RunHit[]; readonly others: readonly RunHit[] } {
  const byPlace = (left: RunHit, right: RunHit): number =>
    placeOf(left, order) - placeOf(right, order);
  const evidence = hits.filter(isEvidenceHit).sort(byPlace);
  const top = stageTop(hits, order).filter((hit) => !isEvidenceHit(hit));
  const others = hits
    .filter((hit) => !isEvidenceHit(hit) && rankIn(hit, order) === null)
    .sort(byPlace);
  return { rows: [...evidence, ...top], others };
}

/** 기대 근거가 든 조각을 뒤 단계에서 순위가 높은 것부터. */
function evidenceHits(hits: readonly RunHit[], rerank: boolean): readonly RunHit[] {
  const stages = [...measuredStages(rerank)].reverse();
  return hits.filter(isEvidenceHit).sort((left, right) => {
    for (const stage of stages) {
      const difference = placeOf(left, stage) - placeOf(right, stage);
      if (difference !== 0) {
        return difference;
      }
    }
    return 0;
  });
}

/** 견줄 기대 근거 조각. 뒤 단계에서 순위가 높은 것을 고른다. 없으면 null 이다. */
export function mainEvidenceHit(hits: readonly RunHit[], rerank: boolean): RunHit | null {
  return evidenceHits(hits, rerank)[0] ?? null;
}

/**
 * 어느 단계의 위쪽 10개에도 없는 기대 근거 조각 모두. 단계마다의 위쪽을 보이는 화면에서는 글을 볼 길이 없어 따로 보인다.
 * 기대 근거가 둘 이상이면 하나가 위쪽에 있어도 나머지가 여기 들 수 있다.
 */
export function evidenceBeyondTop(hits: readonly RunHit[], rerank: boolean): readonly RunHit[] {
  const stages = measuredStages(rerank);
  return evidenceHits(hits, rerank).filter((hit) =>
    stages.every((stage) => rankIn(hit, stage) === null),
  );
}

const SCORE_DIGITS: Record<MeasuredStage, number> = {
  vector: 3,
  keyword: 2,
  fused: 4,
  rerank: 3,
};

/** 점수의 글. 자릿수는 단계의 점수 크기에 맞춘다. */
export function scoreText(stage: MeasuredStage, score: number): string {
  return score.toFixed(SCORE_DIGITS[stage]);
}

/** 질의 하나의 설명 문장. 떨어진 곳마다, 찾은 질의, 평가할 수 없는 질의의 것이 다르다. */
export function querySentence(query: RunQuery, rerank: boolean): string {
  if (query.outcome === "unevaluable") {
    return "평가할 때 기대 근거가 문서와 맞지 않아 평가할 수 없었습니다.";
  }
  if (query.outcome === "found") {
    const stage = finalStage(rerank);
    const rank = query.first_ranks[stage];
    return rank === undefined || rank === null
      ? "기대 근거를 찾았습니다."
      : `${STAGE_LABEL[stage]} ${rankText(rank)}에서 기대 근거를 찾았습니다.`;
  }
  switch (query.miss_cause) {
    case "no_matching_chunk":
      return "맞는 조각이 색인에 없습니다. 기대 근거가 어느 조각에도 온전히 들지 않았습니다.";
    case "not_in_candidates":
      return "기대 근거가 든 조각이 벡터 후보에도 키워드 후보에도 없었습니다.";
    case "lost_in_fusion":
      return rerank
        ? "기대 근거가 든 조각의 합친 순위가 낮아 리랭커에 들지 못했습니다."
        : "기대 근거가 든 조각의 합친 순위가 10위 밖이었습니다.";
    case "lost_in_rerank": {
      const fused = query.first_ranks["fused"];
      return fused === undefined || fused === null
        ? "합친 뒤 10위 밖이던 조각을 리랭커도 10위 안으로 올리지 못했습니다."
        : `합친 뒤 ${rankText(fused)}였던 조각을 리랭커가 10위 밖으로 내렸습니다.`;
    }
    case null:
      return "기대 근거를 놓쳤습니다.";
  }
}

/** "목록 옆" 판에서 접어 둔 순위를 펼치는 단추의 글. */
export function hiddenRanksLabel(ranks: readonly number[]): string {
  const [first, last] = [rankText(ranks[0] ?? null), rankText(ranks.at(-1) ?? null)];
  if (ranks.length === 1) {
    return `${first} 보기`;
  }
  return ranks.length === 2
    ? `${first}와 ${last} 보기`
    : `${first}부터 ${last}까지 ${String(ranks.length)}개 보기`;
}

/** 좁은 자리(표의 머리, 좁은 화면의 단추)에서 쓰는 단계 이름. */
export const SHORT_STAGE: Record<MeasuredStage, string> = {
  vector: "벡터",
  keyword: "키워드",
  fused: "합친 뒤",
  rerank: "리랭크 뒤",
};

/** 질의 결과의 이름. */
export const OUTCOME_LABEL: Record<RunQuery["outcome"], string> = {
  found: "찾음",
  missed: "놓침",
  unevaluable: "평가할 수 없음",
};

/** 문체와 꼬리표를 한 줄로. */
export function queryKindText(query: Pick<RunQuery, "style" | "tags">): string {
  return [STYLE_LABEL[query.style], ...query.tags].join(", ");
}
