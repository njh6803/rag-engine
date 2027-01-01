// 대시보드가 서버의 집계와 지식베이스 목록을 읽는 자리(admin 명세 "화면", 티켓 13). 요청 함수는 성공하면 값을 돌려주고 실패하면
// `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 원천 표는 원천 목록(`api/sources`)을 그대로 쓴다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { readKnowledgeBaseList, type KnowledgeBaseSummary } from "../knowledgeBases";
import { adminClient } from "../session";

export type Dashboard = components["schemas"]["DashboardResponse"];
export type KnowledgeBase = KnowledgeBaseSummary;
export type BackupStatus = components["schemas"]["BackupStatusResponse"];
export type BackupWarning = components["schemas"]["BackupWarningResponse"];
export type FailedDocuments = Dashboard["failed_documents"];
export type SearchCopy = Dashboard["search_copy"];
export type QdrantStatus = SearchCopy["status"];
export type PreparingKnowledgeBase = SearchCopy["knowledge_bases"][number];
export type FailedReingestion = components["schemas"]["FailedDocumentsReingestedResponse"];

// 지식베이스 목록을 읽는 것과 재색인 시작은 지식베이스 화면과 같은 요청이라 `api/knowledgeBases` 에 두고 여기서 다시 내보낸다.
export { readKnowledgeBaseList, startReindex } from "../knowledgeBases";
export type { Installation, KnowledgeBaseList } from "../knowledgeBases";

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

/** 지식베이스 목록. 지식베이스마다 현재 색인 버전의 번호와 조각 수, 만드는 중인 버전의 진행이 든다. */
export async function readKnowledgeBases(): Promise<readonly KnowledgeBase[]> {
  return (await readKnowledgeBaseList()).knowledgeBases;
}

/**
 * 상태가 '실패'인 문서를 모두 다시 수집한다(`POST /api/v1/admin/documents/reingest-failed`). 서버는 한 요청에 정해진 시간까지만
 * 일하고, 다시 수집을 건 수와 손대지 못한 수를 202 로 답한다.
 */
export async function reingestFailedDocuments(): Promise<FailedReingestion> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/documents/reingest-failed")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status !== 202 || data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}
