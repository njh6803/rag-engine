"use client";

// 질의 하나의 화면에서 마지막에 고른 보기(eval-screen 명세 "화면"의 "결과", 티켓 15). 브라우저의 저장소에 값 하나로 두고 계정에는
// 저장하지 않는다. 저장소를 쓸 수 없는 브라우저(읽거나 쓰면 던진다)에서는 처음 보기로 열고 그 화면에서만 기억한다.

import { useState } from "react";

export const QUERY_VIEWS = ["stage", "piece", "side"] as const;
/** 단계별, 조각별, 목록 옆. */
export type QueryView = (typeof QUERY_VIEWS)[number];

const KEY = "rag-engine.evaluation-query-view";

export function isQueryView(value: string): value is QueryView {
  const known: readonly string[] = QUERY_VIEWS;
  return known.includes(value);
}

function stored(): QueryView {
  try {
    const value = localStorage.getItem(KEY) ?? "";
    return isQueryView(value) ? value : "stage";
  } catch {
    return "stage";
  }
}

export function useQueryView(): readonly [QueryView, (view: QueryView) => void] {
  const [view, setView] = useState(stored);
  const choose = (next: QueryView): void => {
    setView(next);
    try {
      localStorage.setItem(KEY, next);
    } catch {
      // 저장하지 못해도 고른 보기는 이 화면에 남는다.
    }
  };
  return [view, choose];
}
