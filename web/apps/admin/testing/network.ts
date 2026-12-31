// 화면 시험의 가짜 네트워크. 가짜는 바깥 경계(HTTP) 하나에만 두고 그 안(생성 클라이언트, SWR)은 진짜다. 핸들러의 응답 본문은
// 생성 타입으로 적는다. 계약이 바뀌면 핸들러가 컴파일에서 깨진다.

import type { components } from "@rag-engine/api-client";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

/**
 * 모든 화면의 메뉴가 읽는 "확인 필요"는 비어 있는 것이 기본이다(화면의 틀 `AdminScreen`). 항목을 볼 시험은 `network.use` 로
 * 덮는다. 기본 처리기는 `resetHandlers` 뒤에도 남는다.
 */
export const network = setupServer(
  // 브라우저가 없는 시험(node)도 이 파일을 가져오므로 출처를 쓰지 않는다.
  http.get("*/api/v1/admin/evaluation-attention", () =>
    HttpResponse.json({ evaluation_attention: [] }),
  ),
);

/** 처리하지 않은 요청(메서드와 주소). 시험이 끝날 때 비어 있어야 한다. setup.ts 가 본다. */
export const unhandled: string[] = [];

/** 화면이 부르는 주소. 지금 화면의 출처에서 `/api/v1` 아래 절대 주소다. */
export function api(path: string): string {
  return new URL(`/api/v1${path}`, location.origin).href;
}

type ErrorCode = components["schemas"]["ErrorCode"];

/** 서버가 내는 Problem Details 본문. 응답은 `application/problem+json` 이다. */
export function problem(
  code: ErrorCode,
  title: string,
  status: number,
  requestId = "0190f2c1-0000-7000-8000-000000000001",
): components["schemas"]["ProblemDetails"] {
  return { type: "about:blank", title, status, code, request_id: requestId };
}
