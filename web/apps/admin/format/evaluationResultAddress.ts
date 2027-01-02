// 끝난 평가의 결과 화면이 주소의 질의 인자에 싣는 탭과 거르기(eval-screen 명세 "화면", 티켓 14). 모르는 탭, 문체, 떨어진 곳, 결과와
// 쉼표가 든 꼬리표는 거르지 않는다. 쓰인 적 없는 꼬리표는 그대로 걸러 빈 목록이 된다. 떨어진 곳은 "놓친 질의" 탭에서만, 결과는
// "모든 질의" 탭에서만 읽는다.

import type { RunQueryFilter } from "../api/evaluations/runs";
import { isQueryStyle } from "./evaluations";
import { isMissCause, isRunOutcome } from "./evaluationResults";

export const RESULT_TABS = [
  "summary",
  "miss",
  "unevaluable",
  "all",
  "settings",
  "candidates",
] as const;
export type ResultTab = (typeof RESULT_TABS)[number];

export function isResultTab(value: string): value is ResultTab {
  const known: readonly string[] = RESULT_TABS;
  return known.includes(value);
}

/** 질의를 거르지 않는 조건. */
export const NO_RUN_FILTER: RunQueryFilter = {
  outcome: null,
  style: null,
  tag: null,
  untagged: false,
  missCause: null,
};

export interface ResultAddress {
  readonly tab: ResultTab;
  readonly filter: RunQueryFilter;
}

export function resultAddress(url: URL): ResultAddress {
  const params = url.searchParams;
  const tab = params.get("tab") ?? "";
  const shown: ResultTab = isResultTab(tab) ? tab : "summary";
  const style = params.get("style") ?? "";
  const untagged = params.get("untagged") === "true";
  const tag = params.get("tag");
  const cause = params.get("miss_cause") ?? "";
  const outcome = params.get("outcome") ?? "";
  return {
    tab: shown,
    filter: {
      style: isQueryStyle(style) ? style : null,
      tag: untagged || tag === null || tag === "" || tag.includes(",") ? null : tag,
      untagged,
      missCause: shown === "miss" && isMissCause(cause) ? cause : null,
      outcome: shown === "all" && isRunOutcome(outcome) ? outcome : null,
    },
  };
}

/** 탭과 거르기를 주소의 질의 인자에 쓴다. 거르지 않는 칸과 처음 탭은 지운다. */
export function resultParams(params: URLSearchParams, { tab, filter }: ResultAddress): void {
  const values: ReadonlyArray<readonly [string, string | null]> = [
    ["tab", tab === "summary" ? null : tab],
    ["style", filter.style],
    ["tag", filter.tag],
    ["untagged", filter.untagged ? "true" : null],
    ["miss_cause", filter.missCause],
    ["outcome", filter.outcome],
  ];
  for (const [name, value] of values) {
    if (value === null) {
      params.delete(name);
    } else {
      params.set(name, value);
    }
  }
}

function withParams(path: string, address: ResultAddress): string {
  const params = new URLSearchParams();
  resultParams(params, address);
  const query = params.toString();
  return query === "" ? path : `${path}?${query}`;
}

/** 그 탭과 거르기를 보이는 결과 화면의 주소. */
export function runAddress(runId: string, address: ResultAddress): string {
  return withParams(`/evaluations/runs/${runId}`, address);
}

/** 질의 하나의 화면 주소. 어느 목록에서 왔는지(탭과 거르기)를 함께 실어, 앞 질의와 다음 질의가 그 목록을 따른다. */
export function runQueryAddress(runId: string, queryId: string, address: ResultAddress): string {
  return withParams(`/evaluations/runs/${runId}/queries/${queryId}`, address);
}

/** 그 탭이 읽을 질의의 거르기. 질의를 보이지 않는 탭이면 null 이다. */
export function runQueryFilterOf({ tab, filter }: ResultAddress): RunQueryFilter | null {
  if (tab === "miss") {
    return { ...filter, outcome: "missed" };
  }
  if (tab === "unevaluable") {
    return { ...NO_RUN_FILTER, outcome: "unevaluable" };
  }
  return tab === "all" ? filter : null;
}
