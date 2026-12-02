// 대시보드의 읽기 훅(admin 명세 "화면", 티켓 13). 셋을 따로 읽고 모두 30초마다 다시 읽는다. 도는 것이 있어도 5초로 줄이지 않는다.
// 이 화면은 값을 훑어보는 곳이라 화면 위의 "30초마다 새로 읽습니다" 와 읽는 간격이 같아야 한다. 원천 목록은 원천 화면과 같은
// 값을 읽지만 키를 따로 둔다(같은 키를 두 곳에서 주기로 읽지 않는다).

import {
  readDashboard,
  readKnowledgeBases,
  type Dashboard,
  type KnowledgeBase,
} from "../../../api/dashboard";
import { readSources, type Source } from "../../../api/sources";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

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

/** 지식베이스 목록. 색인 칸이 쓴다. */
export function useDashboardKnowledgeBases(): PolledRead<readonly KnowledgeBase[]> {
  return usePolledRead(dashboardKeys.knowledgeBases(), readKnowledgeBases);
}
