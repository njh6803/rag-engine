// 지식베이스 화면의 훅(group-kb 명세 "화면", 티켓 06). 목록과 지식베이스 하나는 `usePolledRead` 로 30초마다 읽는다. 재색인이 도는 동안은
// 5초마다 읽어 진행 줄이 움직이게 한다. 쓰기(생성, 재색인 시작)는 한 번에 하나만 가고, 실패는 요청을 보낸 창이 들고 보인다. 창이
// 성공으로 닫히면 쓰는 쪽이 아래 화면을 서버에서 다시 읽는다.

import {
  type KnowledgeBaseDetail,
  type KnowledgeBaseList,
  readKnowledgeBase,
  readKnowledgeBaseList,
} from "../../../api/knowledgeBases";
import { type PolledRead, usePolledRead } from "../../usePolledRead";
import { type GroupAction, useGroupAction } from "../groups";

export const knowledgeBaseKeys = {
  list: () => ["knowledge-bases"] as const,
  one: (id: string) => ["knowledge-base", id] as const,
};

/** 지식베이스 목록과 설치가 정하는 값. 목록은 재색인이 도는 지식베이스가 있으면 5초마다 읽는다. */
export function useKnowledgeBaseList(): PolledRead<KnowledgeBaseList> {
  return usePolledRead(knowledgeBaseKeys.list(), readKnowledgeBaseList, {
    busy: (list) => list.knowledgeBases.some((knowledgeBase) => knowledgeBase.building !== null),
  });
}

/** 지식베이스 하나. 없는 UUID 이면 읽기가 404 `knowledge_base_not_found` 로 실패한다. 재색인이 돌면 5초마다 읽는다. */
export function useKnowledgeBase(id: string): PolledRead<KnowledgeBaseDetail> {
  return usePolledRead(knowledgeBaseKeys.one(id), () => readKnowledgeBase(id), {
    busy: (knowledgeBase) => knowledgeBase.building !== null,
  });
}

/** 쓰기 요청 하나의 상태. 그룹 화면의 쓰기와 같은 모양이다. */
export type KnowledgeBaseAction = GroupAction;

/** 쓰기 요청을 하나씩 보내고 그 실패를 든다. 요청 함수는 실패를 모두 `RequestFailure` 로 던진다. */
export function useKnowledgeBaseAction(): KnowledgeBaseAction {
  return useGroupAction();
}
