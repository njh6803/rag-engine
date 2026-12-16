// 시스템 화면이 서버에서 읽고 쓰는 자리(diag-bundle 명세 "화면", "관리 API", 티켓 13). 요청 함수는 성공하면 값을 돌려주고 실패하면
// `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 이 함수들은 SWR 의 읽기 함수나 이벤트 처리기에서만 부른다(클라이언트가
// `location` 을 읽으므로 브라우저에서만 선다). 이 파일은 계약 파일을 고치지 않고 12번 티켓이 만든 생성 클라이언트를 쓴다.
//
// 묶음을 만드는 요청(`POST /diagnostic-bundles`)은 이 티켓이 부르지 않는다. 14번 티켓이 더한다.

import type { components } from "@rag-engine/api-client";
import { failureOf, RequestFailure, unreachable } from "../failure";
import { adminClient } from "../session";

export type DiagnosticBundleList = components["schemas"]["DiagnosticBundleListResponse"];
export type DiagnosticBundle = components["schemas"]["DiagnosticBundleResponse"];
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
