// 화면 시험의 격리. 시험마다 그린 것을 걷고, MSW 가 받은 응답 틀을 되돌리고, 화면 이동의 기록과 갱신 규칙의 탭 상태를
// 비운다. SWR 캐시는 render.tsx 가 그릴 때마다 새로 둔다.
//
// 처리하지 않은 요청은 에러다. MSW 의 "error" 전략은 그 요청을 네트워크 오류로 끝내고 콘솔에 찍기만 해서, 화면이 그것을
// "서버에 닿지 못했습니다"로 보이면 시험은 초록일 수 있다. 그래서 사건으로 받아 적고 시험이 끝날 때 비어 있는지 본다. 화면이
// 부르지 말아야 할 경로를 부르면 그 시험이 빨갛다.

import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, expect, vi } from "vitest";
import { goTo } from "../api/session";
import { resetRuleStateForTest } from "../api/session/rule";
import { network, unhandled } from "./network";
import { scrollIntoView } from "./scroll";
import { DEFAULT_WIDTH, matchMedia, setViewportWidth } from "./viewport";

// 화면 이동은 jsdom 이 지원하지 않는다(`location.assign`). 시험은 어디로 보냈는지만 본다(`testing/session.ts` 의 `visited`).
vi.mock("../api/session/navigation", () => ({ goTo: vi.fn() }));

// jsdom 은 요소를 보이는 자리로 옮기는 `scrollIntoView` 가 없다. 문서 화면이 고른 조각의 자리로 옮기는 데 쓰므로 호출만 받아 적는다.
Element.prototype.scrollIntoView = scrollIntoView;

// jsdom 은 `window.matchMedia` 도 없다. 질의 하나의 화면이 좁은 폭을 가려 배치를 바꾼다.
window.matchMedia = matchMedia;

beforeAll(() => {
  network.events.on("request:unhandled", ({ request }) => {
    unhandled.push(`${request.method} ${request.url}`);
  });
  network.listen({ onUnhandledFrame: "error" });
});

afterEach(() => {
  cleanup();
  network.resetHandlers();
  vi.mocked(goTo).mockClear();
  scrollIntoView.mockClear();
  resetRuleStateForTest();
  setViewportWidth(DEFAULT_WIDTH);
  localStorage.clear();
  history.replaceState(null, "", "/");
  expect(unhandled.splice(0), "처리하지 않은 요청이 있다").toEqual([]);
});

afterAll(() => {
  network.close();
});
