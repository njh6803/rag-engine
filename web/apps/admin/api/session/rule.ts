// 화면이 갱신을 부르는 규칙(admin 명세 "화면"). 화면의 모든 요청이 지나는 클라이언트의 중간 층 하나에 둔다. 한 자리라서
// 화면마다 갱신을 다르게 쓰지 못한다. agent-os 의 관리 화면(`web/apps/admin/api/session/rule.ts`)을 본떴다.
//
// - 요청이 401 을 받으면 갱신을 한 번 부르고, 204 면 처음 요청을 한 번 다시 보낸다. 다시 보낸 요청이 또 401 이면 갱신을
//   다시 부르지 않고 로그인 화면으로 간다(같은 요청이 갱신을 끝없이 되풀이하지 않게 한다).
// - 같은 탭의 갱신은 하나다. 도는 갱신이 있으면 401 을 받은 다른 요청은 새 갱신을 보내지 않고 그것을 함께 기다린다.
// - 갱신이 401 이면 `/login?next=<지금 주소>&notice=expired` 로 간다. 다만 이 탭이 로그인한 상태를 한 번도 보지 못한 채
//   "지금 누구인지"(`GET /api/v1/auth/me`)가 갱신까지 401 이면 알림 없이 `/login?next=<지금 주소>` 다. 로그인하지 않고
//   주소를 연 사람에게 "로그인이 끝났습니다"를 알릴 일이 아니다. 갱신이 그 밖의 실패(네트워크, 5xx)면 로그인이 끝났는지
//   모르므로 보내지 않고 처음 401 을 그대로 돌려준다.
// - 로그인, 갱신, 첫 계정 확인, 링크로 비밀번호 정하기는 이 규칙을 지나지 않는다. 앞의 셋은 로그인 상태를 만들거나 로그인하기
//   전에 묻는 요청이고, 마지막은 로그인 없이 쓰는 화면의 요청이다. 링크로 비밀번호 정하기의 경로(서버)와 그 요청 함수는
//   다른 티켓(06, 11)이 더하지만 이 목록에는 미리 든다.
//
// 갱신하고 다시 보내는 일을 SWR 이 결과를 받기 전에 끝낸다. 요청 함수 안에서 끝나므로 SWR 은 실패를 보지 못한다. SWR 은
// 읽기가 실패하면 실패가 걷힐 때까지 주기 읽기를 쉬기 때문이다(agent-os 의 관리 화면에서 본 동작이고 이 저장소에서 따로 재지는
// 않았다. 그래서 `hooks/usePolledRead` 가 읽기를 던지지 않게 감싼다).
//
// 로그아웃이 끝난 뒤에는 늦게 온 401 이 로그인 화면으로 보내지 않는다. 그 이동은 로그아웃을 부른 쪽이 `logged-out` 알림으로
// 하고, 규칙이 `expired` 로 덮으면 알림이 틀린다.

import type { AdminMiddleware } from "@rag-engine/api-client";
import { currentPlace, isPublicPath, loginAddress } from "./address";
import { goTo } from "./navigation";

const AUTH = "/api/v1/auth";
const ME = `${AUTH}/me`;
const LOGOUT = `${AUTH}/logout`;

/** 규칙을 지나지 않는 경로. 서버가 로그인 없이 여는 경로 넷이다. */
const OUTSIDE_RULE: ReadonlySet<string> = new Set([
  `${AUTH}/login`,
  `${AUTH}/refresh`,
  `${AUTH}/setup`,
  `${AUTH}/set-password`,
]);

/** 갱신의 결과. 갱신됐다, 로그인이 끝났다, 끝났는지 모른다(네트워크나 5xx). */
type Renewal = "renewed" | "ended" | "unknown";

/** 다시 보낼 복사본. 처음 요청은 보내면서 본문을 쓰므로 보내기 전에 복사해 둔다. 요청마다 `id` 가 다르다. */
const copies = new Map<string, Request>();

/** 도는 갱신. 있으면 새로 보내지 않고 이것을 함께 기다린다. */
let running: Promise<Renewal> | null = null;

/** 이 탭이 로그인한 상태를 한 번이라도 읽었는가("지금 누구인지"가 200 을 받았다). 알림을 고르는 데 쓴다. */
let signedInSeen = false;

/** 이 탭이 로그아웃을 끝냈는가(204 를 받았거나 거절된 갱신이 쿠키를 지웠다). 끝낸 뒤의 이동은 로그아웃을 부른 쪽이 한다. */
let loggedOut = false;

async function refresh(request: () => Promise<Response>): Promise<Renewal> {
  try {
    const response = await request();
    if (response.status === 204) {
      return "renewed";
    }
    return response.status === 401 ? "ended" : "unknown";
  } catch {
    // 응답을 받지 못했다. 로그인이 끝났는지는 모르므로 로그인 화면으로 보내지 않는다.
    return "unknown";
  }
}

function refreshOnce(request: () => Promise<Response>): Promise<Renewal> {
  running ??= refresh(request).finally(() => {
    running = null;
  });
  return running;
}

/**
 * 로그인이 끝났다고 보고 로그인 화면으로 보낸다. 지금 화면이 로그인 없이 열리는 화면이면(로그인 화면 자신이 "지금
 * 누구인지"를 읽는 때) 보내지 않는다. 이미 그 자리다.
 */
function leave(schemaPath: string): void {
  if (loggedOut || isPublicPath(location.pathname)) {
    return;
  }
  if (schemaPath === ME && !signedInSeen) {
    goTo(loginAddress({ next: currentPlace() }));
  } else {
    goTo(loginAddress({ next: currentPlace(), notice: "expired" }));
  }
}

export const refreshRule: AdminMiddleware = {
  onRequest({ request, schemaPath, id }) {
    if (!OUTSIDE_RULE.has(schemaPath)) {
      copies.set(id, request.clone());
    }
    return undefined;
  },
  async onResponse({ response, schemaPath, options, id }) {
    const copy = copies.get(id);
    copies.delete(id);
    if (schemaPath === ME && response.status === 200) {
      signedInSeen = true;
    }
    if (schemaPath === LOGOUT && response.status === 204) {
      loggedOut = true;
    }
    if (copy === undefined || response.status !== 401) {
      return undefined;
    }
    // 브라우저의 `fetch` 는 `options` 의 메서드로 부르면 "Illegal invocation" 이 나서 갱신이 나가지도 못한 채 "모름"이 된다.
    // 그래서 함수만 꺼내 부른다.
    const send = options.fetch;
    const outcome = await refreshOnce(() =>
      send(new Request(`${options.baseUrl}${AUTH}/refresh`, { method: "POST" })),
    );
    if (outcome === "unknown") {
      return undefined;
    }
    if (outcome === "ended") {
      if (schemaPath === LOGOUT) {
        // 거절된 갱신은 쿠키를 지우는 줄 둘을 싣는다. 로그아웃이 204 로 끝난 것과 같다.
        loggedOut = true;
        return new Response(null, { status: 204 });
      }
      leave(schemaPath);
      return undefined;
    }
    const again = await send(copy);
    // 갱신으로 이어진 뒤 처음 읽은 "지금 누구인지"도 로그인한 상태를 본 것이다. 이것을 세지 않으면 탭을 연 뒤 30초 안에
    // 로그인이 끝날 때 "로그인이 끝났습니다" 알림이 빠진다.
    if (schemaPath === ME && again.status === 200) {
      signedInSeen = true;
    }
    if (schemaPath === LOGOUT && again.status === 204) {
      loggedOut = true;
    }
    // 다시 보낸 로그아웃이 또 401 이면 쿠키를 지우는 응답을 받지 못한 것이다. 로그인 화면으로 보내지 않고 부른 쪽이
    // "로그아웃하지 못했습니다"를 보이게 둔다. 갱신용 번호가 브라우저에 남기 때문이다.
    if (again.status === 401 && schemaPath !== LOGOUT) {
      leave(schemaPath);
    }
    return again;
  },
  onError({ id }) {
    copies.delete(id);
    return undefined;
  },
};

/** 시험이 탭마다 새로 시작하는 상태(모듈 상태)를 되돌린다. */
export function resetRuleStateForTest(): void {
  copies.clear();
  running = null;
  signedInSeen = false;
  loggedOut = false;
}
