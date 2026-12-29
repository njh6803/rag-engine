// 대시보드의 읽기 훅(admin 명세 "화면", 티켓 13). 셋을 따로 읽고 모두 30초마다 다시 읽는다. 도는 것이 있어도 5초로 줄이지 않는다.
// 이 화면은 값을 훑어보는 곳이라 화면 위의 "30초마다 새로 읽습니다" 와 읽는 간격이 같아야 한다. 원천 목록은 원천 화면과 같은
// 값을 읽지만 키를 따로 둔다(같은 키를 두 곳에서 주기로 읽지 않는다).

import { useCallback, useEffect, useState } from "react";
import {
  readDashboard,
  readKnowledgeBaseList,
  startReindex,
  type Dashboard,
  type KnowledgeBase,
  type KnowledgeBaseList,
} from "../../../api/dashboard";
import type { RequestFailure } from "../../../api/failure";
import { readSources, type Source } from "../../../api/sources";
import { attentionRows } from "../../../format/dashboard";
import { type PolledRead, usePolledRead } from "../../usePolledRead";
import { useSourceAction } from "../sources";

export const dashboardKeys = {
  totals: () => ["dashboard", "totals"] as const,
  sources: () => ["dashboard", "sources"] as const,
  knowledgeBases: () => ["dashboard", "knowledge-bases"] as const,
};

/** 문서와 조각의 수, 최근 24시간의 검색 지연. */
export function useDashboardTotals(): PolledRead<Dashboard> {
  return usePolledRead(dashboardKeys.totals(), readDashboard);
}

/** 원천 목록. 지운 원천도 함께 읽고 어느 것을 보일지는 화면이 거른다. */
export function useDashboardSources(): PolledRead<readonly Source[]> {
  return usePolledRead(dashboardKeys.sources(), readSources);
}

/** 지식베이스 목록과 설치가 정하는 값. 확인 필요 상자와 색인 칸이 쓴다. */
export function useDashboardKnowledgeBases(): PolledRead<KnowledgeBaseList> {
  return usePolledRead(dashboardKeys.knowledgeBases(), readKnowledgeBaseList);
}

/** "재색인 시작" 단추 하나의 상태. */
export interface ReindexAction {
  /** 요청이 가는 동안 참이다. */
  readonly pending: boolean;
  /** 마지막 요청의 실패와 그 요청이 겨눈 지식베이스(UUID). 다음 요청을 보내면 걷힌다. */
  readonly failure: { readonly id: string; readonly error: RequestFailure } | null;
  /** 그 지식베이스(UUID)의 재색인을 시작한다. 성공하면 `onStarted` 를 부른다. */
  readonly start: (id: string) => void;
}

/**
 * 재색인 시작 요청을 한 번에 하나만 보낸다. 성공하면 `onStarted` 로 지식베이스 목록을 바로 다시 읽게 해, 다음 주기를 기다리지
 * 않고 경고 줄이 진행 줄로 바뀌게 한다.
 */
export function useReindexAction(
  onStarted: () => void,
  knowledgeBases: readonly KnowledgeBase[] | undefined,
): ReindexAction {
  const { pending, failure, run, clear } = useSourceAction();
  // 실패가 어느 지식베이스의 요청이었는지 함께 든다. 화면이 그 지식베이스의 경고 줄이 서 있을 때만 실패를 보이게 한다.
  const [attempted, setAttempted] = useState<string | null>(null);
  // 실패한 요청이 겨눈 지식베이스의 경고 줄이 더는 없으면(다른 곳에서 먼저 시작해 진행 줄이 선 때처럼) 그 실패를 지운다. 가리기만
  // 하면 그 지식베이스가 나중에 다시 경고 줄로 설 때 누르지도 않은 옛 실패가 되살아난다.
  useEffect(() => {
    if (failure === null || attempted === null || knowledgeBases === undefined) {
      return;
    }
    const stillNeeded = attentionRows(knowledgeBases).some(
      (row) => row.kind === "needed" && row.knowledgeBase.id === attempted,
    );
    if (!stillNeeded) {
      clear();
    }
  }, [failure, attempted, knowledgeBases, clear]);
  const start = useCallback(
    (id: string) => {
      setAttempted(id);
      void run(() => startReindex(id)).then((failed) => {
        if (failed === null) {
          onStarted();
        }
      });
    },
    [run, onStarted],
  );
  return {
    pending,
    failure: failure === null || attempted === null ? null : { id: attempted, error: failure },
    start,
  };
}
