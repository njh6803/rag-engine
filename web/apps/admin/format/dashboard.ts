// 대시보드가 서버의 값을 화면의 말로 가르는 규칙(admin 명세 "화면", 그려 둔 보드 dash). 서버는 칸을 주고 이 파일이 어느 글자로
// 보일지 정한다.

import type { Dashboard, KnowledgeBase } from "../api/dashboard";
import type { Source } from "../api/sources";
import { count } from "./time";

/** "수집 대기" 숫자. 받았지만 작업이 돌지 않는 문서와 작업이 돌고 있는 문서의 합이다. */
export function waitingCount(documents: Dashboard["documents"]): number {
  return documents.waiting + documents.ingesting;
}

/** 첫 설치처럼 문서가 하나도 없는가. 이때는 숫자와 표 대신 시작 안내를 보인다. */
export function hasNoDocuments(dashboard: Dashboard): boolean {
  return dashboard.documents.total === 0;
}

/** 검색 시간(ms)을 `182ms` 꼴로 쓴다. 밀리초 아래는 반올림하고, 천 단위는 쉼표로 끊는다. */
export function milliseconds(value: number): string {
  return `${count(Math.round(value))}ms`;
}

/** 대시보드에 보일 원천들. 지운 원천은 뺀다. 복구하는 중인 원천은 지운 표시가 걷혀 있어 든다. */
export function shownSources(sources: readonly Source[]): readonly Source[] {
  return sources.filter((source) => source.deleted_at === null);
}

/** 색인 칸의 건설 중 문구. 건설 중인 판이 없으면 null 이다. 처리한 문서는 색인했거나 실패한 문서다. */
export function buildingText(knowledgeBase: KnowledgeBase): string | null {
  const building = knowledgeBase.building;
  if (building === null) {
    return null;
  }
  const processed = building.indexed + building.failed;
  return `새 색인 버전을 만드는 중입니다. 문서 ${count(building.total)}건 가운데 ${count(processed)}건을 처리했습니다.`;
}
