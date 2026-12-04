// 생성 클라이언트(ADR 0026). 화면이 서버의 관리 API와 로그인 경로를 부르는 자리다. 인증 토큰을 들지 않는다. 쿠키는
// 브라우저가 같은 출처의 중계(`/api/*`)에 스스로 싣는다. 경로의 키가 `/api/v1/...` 로 시작하므로 기준 주소는 출처
// 하나다(경로를 더하지 않는다).

import createClient, { type Client, type Middleware } from "openapi-fetch";
import type { paths } from "./generated/openapi";

export type AdminClient = Client<paths>;
/** 요청 앞뒤에 끼는 함수 묶음. 화면이 갱신 규칙을 꽂는 자리(`AdminClient.use`)의 타입이다. */
export type AdminMiddleware = Middleware;

/**
 * 관리 화면의 클라이언트. `origin` 은 화면이 열린 출처(`location.origin`)다. 관리자 페이지가 `/api/*` 를 서버로 넘기므로
 * 같은 출처로 부른다.
 */
export function createAdminClient(origin: string): AdminClient {
  return createClient<paths>({ baseUrl: origin });
}
