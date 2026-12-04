// 관리 화면이 로그인 관련 요청을 서버로 보내는 자리(admin 명세 "화면"). 쿠키를 들지 않는 클라이언트 하나를 만들고 갱신 규칙
// (`rule.ts`)을 꽂는다. 쿠키는 브라우저가 같은 출처의 중계(`/api/*`)에 스스로 싣는다. 클라이언트는 부를 때 만든다. 만들 때
// `location` 을 읽으므로 브라우저에서만 설 수 있다. 그래서 이 도메인의 함수들은 SWR 의 읽기 함수나 이벤트 처리기에서만 부른다.
//
// 이 도메인의 요청 가운데 로그인과 첫 계정 확인은 갱신 규칙을 지나지 않는다(`rule.ts`).

import { type AdminClient, type components, createAdminClient } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { refreshRule } from "./rule";

export {
  currentPlace,
  isPublicPath,
  loginAddress,
  nextTarget,
  noticeOf,
  setPasswordAddress,
  type LoginNotice,
} from "./address";
export { goTo } from "./navigation";

export type Me = components["schemas"]["MeResponse"];

let client: AdminClient | null = null;

/** 갱신 규칙이 꽂힌 클라이언트. 탭에 하나다. 같은 탭의 갱신이 하나라는 규칙이 이 하나에 기댄다. */
export function adminClient(): AdminClient {
  if (client === null) {
    client = createAdminClient(location.origin);
    client.use(refreshRule);
  }
  return client;
}

/**
 * 지금 로그인한 계정을 읽는다(`GET /api/v1/auth/me`). 쿠키가 없거나 끝났으면 갱신하고, 갱신까지 실패하면 로그인 화면으로
 * 보낸 뒤 401 의 RequestFailure 를 던진다(로그인 화면 자신이 읽을 때는 보내지 않는다).
 */
export async function readMe(): Promise<Me> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/auth/me")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 첫 계정이 필요한지 로그인 없이 묻는다(`GET /api/v1/auth/setup`). */
export async function readNeedsFirstAccount(): Promise<boolean> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/auth/setup")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.needs_first_account;
}

/**
 * 계정 이름과 비밀번호로 로그인한다(`POST /api/v1/auth/login`). 204 면 서버가 쿠키 둘을 심었다. 401 은 이름이나 비밀번호가
 * 맞지 않거나 로그인할 수 없는 계정이라는 뜻이다. 서버는 어느 쪽인지 알리지 않으므로 던지지 않고 거절로 돌려준다. 그
 * 밖의 실패는 던진다.
 */
export async function logIn(name: string, password: string): Promise<"signed-in" | "rejected"> {
  const { error, response } = await adminClient()
    .POST("/api/v1/auth/login", { body: { name, password } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status === 204) {
    return "signed-in";
  }
  if (response.status === 401) {
    return "rejected";
  }
  throw failureOf(response.status, error);
}

/** 링크로 비밀번호를 정한 결과. 링크가 더 쓸 수 없는 것과 비밀번호 규칙을 어긴 것은 던지지 않고 값으로 돌려준다. */
export type PasswordSetOutcome =
  | { readonly kind: "set" }
  | { readonly kind: "unusable" }
  | { readonly kind: "rejected"; readonly message: string };

/**
 * 링크의 토큰으로 자기 비밀번호를 정한다(`POST /api/v1/auth/set-password`). 로그인 없이 쓰는 요청이라 갱신 규칙을 지나지
 * 않는다. 204 면 정했고(자동으로 로그인시키지 않는다), 404(`link_unusable`)면 링크를 더 쓸 수 없다. 비밀번호 칸의 422 는
 * 서버가 준 문구와 함께 돌려주고, 그 밖의 실패는 던진다.
 */
export async function setPasswordByLink(
  token: string,
  password: string,
): Promise<PasswordSetOutcome> {
  const { error, response } = await adminClient()
    .POST("/api/v1/auth/set-password", { body: { token, password } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status === 204) {
    return { kind: "set" };
  }
  const failure = failureOf(response.status, error);
  if (response.status === 404 && failure.problem?.code === "link_unusable") {
    return { kind: "unusable" };
  }
  const issue = failure.issues.find(({ loc }) => loc.includes("password"));
  if (response.status === 422 && issue !== undefined) {
    return { kind: "rejected", message: issue.msg };
  }
  throw failure;
}

/** 내 비밀번호를 바꾼 결과. 잠김과 칸마다의 거절은 던지지 않고 값으로 돌려준다. */
export type PasswordChangeOutcome =
  | { readonly kind: "changed" }
  | { readonly kind: "locked" }
  | { readonly kind: "wrong-current" }
  | { readonly kind: "rejected"; readonly message: string };

/**
 * 로그인한 계정의 비밀번호를 바꾼다(`POST /api/v1/auth/password`). 204 면 바꿨고 그 계정의 다른 로그인은 끊긴다. 409
 * (`account_locked`)는 잠김이고, 422 는 칸이 가른다. `current_password` 칸이면 지금 비밀번호가 틀린 것이고(서버는 이것을
 * 401 이 아니라 422 로 낸다. 화면이 401 에서 갱신하고 다시 보내 같은 시도를 두 번 세지 않게 하려는 것이다), `new_password`
 * 칸이면 새 비밀번호가 규칙을 어긴 것이다.
 */
export async function changeMyPassword(
  currentPassword: string,
  newPassword: string,
): Promise<PasswordChangeOutcome> {
  const { error, response } = await adminClient()
    .POST("/api/v1/auth/password", {
      body: { current_password: currentPassword, new_password: newPassword },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status === 204) {
    return { kind: "changed" };
  }
  const failure = failureOf(response.status, error);
  if (response.status === 409 && failure.problem?.code === "account_locked") {
    return { kind: "locked" };
  }
  if (response.status === 422) {
    if (failure.issues.some(({ loc }) => loc.includes("current_password"))) {
      return { kind: "wrong-current" };
    }
    const issue = failure.issues.find(({ loc }) => loc.includes("new_password"));
    if (issue !== undefined) {
      return { kind: "rejected", message: issue.msg };
    }
  }
  throw failure;
}

/**
 * 이 로그인을 끊는다(`POST /api/v1/auth/logout`). 쿠키를 지우는 응답(204)을 받아야 끝난 것이다. 쿠키는 HttpOnly 라 화면이
 * 지우지 못한다. 받지 못했으면(네트워크가 끊겼거나 500, 다시 보낸 뒤의 401) 던진다. 짧은 JWT 가 끝나 401 이면 갱신 규칙이
 * 갱신한 뒤 한 번 다시 보낸다. 갱신이 거절돼도 쿠키를 지우는 줄이 왔으므로 204 와 같다.
 */
export async function logOut(): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/auth/logout")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status !== 204) {
    throw failureOf(response.status, error);
  }
}
