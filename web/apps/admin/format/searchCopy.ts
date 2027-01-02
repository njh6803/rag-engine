// 검색 사본(검색이 읽는 Qdrant의 사본)을 채우는 진행을 화면의 말로 바꾸는 규칙(qdrant-search 명세 "화면: 대시보드",
// "화면: 지식베이스", 보드 dash-filling, kb-preparing). 대시보드의 줄과 지식베이스 화면의 알림이 함께 쓴다.

import type { PreparingKnowledgeBase } from "../api/dashboard";
import type { KnowledgeBaseDetail } from "../api/knowledgeBases";
import { count } from "./time";

export const PREPARING_TITLE = "검색을 준비하는 중입니다";

export type CopyState = PreparingKnowledgeBase["state"];

/** 사본의 모습 셋의 말. */
export const COPY_STATE_TEXT = {
  ready: "검색됩니다",
  filling: "채우는 중",
  waiting: "기다리는 중",
} as const satisfies Record<CopyState, string>;

/** `11,200 / 18,902 조각`. */
export function chunkProgressText({
  filled_chunks: filled,
  total_chunks: total,
}: Pick<PreparingKnowledgeBase, "filled_chunks" | "total_chunks">): string {
  return `${count(filled)} / ${count(total)} 조각`;
}

/**
 * 지식베이스 화면에 "검색을 준비하는 중입니다"를 보일 사본의 진행. 사본을 다 채웠거나, 조각이 하나도 없거나(대시보드와 같다),
 * 현재 색인 버전이 없으면 null 이다. Qdrant가 멈춘 동안에도 그대로 보여 막대가 멈춰 있다.
 */
export function preparingCopyOf({
  search_copy: copy,
}: Pick<KnowledgeBaseDetail, "search_copy">): NonNullable<
  KnowledgeBaseDetail["search_copy"]
> | null {
  return copy === null || copy.state === "ready" || copy.total_chunks === 0 ? null : copy;
}
