// 대시보드가 서버의 집계와 지식베이스 목록을 읽는 자리(admin 명세 "화면", 티켓 13). 요청 함수는 성공하면 값을 돌려주고 실패하면
// `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 원천 표는 원천 목록(`api/sources`)을 그대로 쓴다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";

export type Dashboard = components["schemas"]["DashboardResponse"];
export type KnowledgeBase = components["schemas"]["KnowledgeBaseResponse"];
export type BackupStatus = components["schemas"]["BackupStatusResponse"];
export type BackupWarning = components["schemas"]["BackupWarningResponse"];

/**
 * 지식베이스의 재색인을 시작한다. 지식베이스는 이름이 아니라 UUID(`id`)로 가리킨다. 서버가 새 색인 판을 만들고 문서마다 작업을
 * 넣은 뒤 202 로 답한다. 건설 중인 판이 이미 있으면 409 `reindex_in_progress` 를 던진다.
 */
export async function startReindex(knowledgeBaseId: string): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/admin/knowledge-bases/{knowledge_base_id}/reindex", {
      params: { path: { knowledge_base_id: knowledgeBaseId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/** 문서와 조각의 수, 최근 24시간의 검색 지연, 백업 경고. */
export async function readDashboard(): Promise<Dashboard> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/dashboard")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 지식베이스 목록. 지식베이스마다 현재 색인 판의 번호와 조각 수, 건설 중인 판의 진행이 든다. */
export async function readKnowledgeBases(): Promise<readonly KnowledgeBase[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/knowledge-bases")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.knowledge_bases;
}
