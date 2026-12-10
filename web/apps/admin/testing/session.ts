// 화면 시험의 로그인 도우미. 관리자 페이지는 쿠키로 로그인하고, 화면은 "지금 누구인지"(`GET /api/v1/auth/me`)를 읽어서만
// 로그인했는지 안다. 그래서 로그인한 화면을 그리는 시험은 그 읽기에 답한다. 쿠키는 HttpOnly 라 시험이 만지지 않는다. 가짜는 HTTP
// 하나에만 둔다.
//
// 화면 이동(`goTo`)은 `setup.ts` 가 가짜로 바꿔 두었다. 시험은 `visited()` 로 어디로 보냈는지 본다.

import type { BackupStatus } from "../api/backups";
import type { Me } from "../api/session";
import { goTo } from "../api/session";
import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import { aBackupStatus } from "./dashboard";
import { api, network, problem } from "./network";

/** 기본 계정. 시스템 관리자다. */
export const ME: Me = {
  name: "kim.dev",
  tier: "system_admin",
  token_minutes: 5,
  max_upload_mb: 100,
};

/**
 * 로그인한 채로 둔다. `GET /api/v1/auth/me` 가 계정을 돌려준다. 갱신 경로는 쓰지 않는다. 시스템 관리자의 화면은 틀이 뜰 때
 * 옆 탐색의 경고 세모를 정하려고 백업 상태(`GET /api/v1/admin/backup-status`)를 한 번 읽으므로, 그 경로는 경고가 없는 값으로
 * 답해 둔다. 경고를 보려는 시험은 이 호출 뒤에 같은 경로를 `network.use` 로 다시 정한다. 관리자의 화면은 그 경로를 부르지
 * 않으므로 답을 두지 않는다(부르면 처리하지 않은 요청이 시험을 실패시킨다).
 */
export function signedIn(me: Partial<Me> = {}): void {
  const account = { ...ME, ...me };
  network.use(http.get(api("/auth/me"), () => HttpResponse.json(account)));
  if (account.tier === "system_admin") {
    servingBackupStatus();
  }
}

/** 백업 상태 경로(`GET /api/v1/admin/backup-status`)가 이 상태로 답하게 한다. 기본은 경고가 없는 상태다. */
export function servingBackupStatus(status: BackupStatus = aBackupStatus()): void {
  network.use(http.get(api("/admin/backup-status"), () => HttpResponse.json(status)));
}

/** 로그인하지 않은 채로 둔다. 지금 누구인지도 갱신도 401 이다. */
export function signedOut(): void {
  network.use(
    http.get(api("/auth/me"), () =>
      HttpResponse.json(problem("unauthenticated", "로그인이 필요합니다", 401), { status: 401 }),
    ),
    http.post(api("/auth/refresh"), () =>
      HttpResponse.json(problem("unauthenticated", "로그인이 필요합니다", 401), { status: 401 }),
    ),
  );
}

/** 화면이 `goTo` 로 보낸 주소들. 보낸 차례다. */
export function visited(): string[] {
  return vi.mocked(goTo).mock.calls.map(([href]) => href);
}
