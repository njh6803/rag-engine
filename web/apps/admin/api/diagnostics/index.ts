// 시스템 화면이 서버에서 읽고 쓰는 자리(diag-bundle 명세 "화면", "관리 API", 티켓 13). 요청 함수는 성공하면 값을 돌려주고 실패하면
// `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 이 함수들은 SWR 의 읽기 함수나 이벤트 처리기에서만 부른다(클라이언트가
// `location` 을 읽으므로 브라우저에서만 선다). 이 파일은 계약 파일을 고치지 않고 12번 티켓이 만든 생성 클라이언트를 쓴다.
//
// 묶음을 만드는 요청(`POST /diagnostic-bundles`, 티켓 14)은 서버가 그 자리에서 점검을 끝내고 답한다. 서버는 20초에 점검을
// 끊지만 관리자 페이지의 중계는 30초 남짓에 본문이 글자뿐인 500 을 내므로, 그런 실패는 `createFailureKind` 가 시간 초과로 본다.

import type { components } from "@rag-engine/api-client";
import { failureOf, RequestFailure, unreachable } from "../failure";
import { adminClient } from "../session";

export type DiagnosticBundleList = components["schemas"]["DiagnosticBundleListResponse"];
export type DiagnosticBundle = components["schemas"]["DiagnosticBundleResponse"];
export type CreatedDiagnosticBundle = components["schemas"]["DiagnosticBundleCreatedResponse"];
export type LatestDiagnosticBundle = components["schemas"]["LatestDiagnosticBundleResponse"];
export type DiagnosticCheck = components["schemas"]["DiagnosticCheckResponse"];
export type ReleaseInfo = components["schemas"]["ReleaseInfoResponse"];
export type ContractVersion = components["schemas"]["ContractVersionResponse"];

/** 목록을 읽다가 묶음 폴더가 없거나 쓸 수 없다고 답받은 실패인가(503 `diagnostic_folder_unavailable`). */
export function isFolderUnavailable(cause: unknown): boolean {
  return (
    cause instanceof RequestFailure &&
    cause.status === 503 &&
    cause.problem !== null &&
    cause.problem.code === "diagnostic_folder_unavailable"
  );
}

/** 묶음을 만들다 실패한 갈래. 화면이 보일 글을 이것으로 고른다. */
export type CreateFailureKind =
  "timeout" | "in_progress" | "write_failed" | "folder_unavailable" | "other";

/**
 * 묶음을 만드는 요청의 실패를 가른다. 문제 응답 모양의 실패는 오류 코드로 가른다. 문제 응답 모양이 아닌 실패는 응답을 받지 못한
 * 것(연결이 끊김)과 본문이 글자뿐인 5xx(중계의 한도를 넘긴 500, 프록시의 504)이고, 모두 서버가 아직 점검하는 중일 수 있어
 * 시간 초과로 본다. 문제 응답 모양이 아닌 4xx 는 시간 초과와 닮지 않아 다른 실패다.
 */
export function createFailureKind(cause: unknown): CreateFailureKind {
  if (!(cause instanceof RequestFailure)) {
    return "other";
  }
  if (cause.problem === null) {
    return cause.status === null || cause.status >= 500 ? "timeout" : "other";
  }
  switch (cause.problem.code) {
    case "diagnostic_bundle_in_progress":
      return "in_progress";
    case "diagnostic_bundle_write_failed":
      return "write_failed";
    case "diagnostic_folder_unavailable":
      return "folder_unavailable";
    default:
      return "other";
  }
}

/** 묶음의 내려받기 경로. 화면 안의 링크가 같은 출처로 연다(쿠키 요청). 이름의 꼴은 서버가 거른다. */
export function diagnosticBundlePath(name: string): string {
  return `/api/v1/admin/diagnostic-bundles/${encodeURIComponent(name)}`;
}

/**
 * 진단 묶음의 목록(`GET /api/v1/admin/diagnostic-bundles`). 최근 것부터이고 쪽을 나누지 않는다. 묶음 폴더가 없거나 쓸 수
 * 없으면 503 `diagnostic_folder_unavailable` 을 던진다.
 */
export async function readDiagnosticBundles(): Promise<DiagnosticBundleList> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/diagnostic-bundles")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 릴리스 번호와 계약마다의 버전(`GET /api/v1/admin/release`). 서버에서 `rag-engine --version` 을 친 것과 같다. */
export async function readReleaseInfo(): Promise<ReleaseInfo> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/release")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/**
 * 진단 묶음을 만든다(`POST /api/v1/admin/diagnostic-bundles`). 본문은 없다. 201 이면 새 묶음의 이름과 점검 결과를 돌려준다. 이미
 * 만드는 중이면 409 `diagnostic_bundle_in_progress`, 묶음 폴더를 쓸 수 없으면 503 `diagnostic_folder_unavailable`, 파일을 쓰지
 * 못하면 503 `diagnostic_bundle_write_failed` 를 던진다.
 */
export async function createDiagnosticBundle(): Promise<CreatedDiagnosticBundle> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/diagnostic-bundles")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/**
 * 묶음 하나를 지운다(`DELETE /api/v1/admin/diagnostic-bundles/{name}`). 이미 없으면 404 `diagnostic_bundle_not_found` 를 던진다.
 * 그 404 를 성공으로 다루는 일은 부르는 쪽(훅)이 한다.
 */
export async function deleteDiagnosticBundle(name: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/diagnostic-bundles/{name}", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}
