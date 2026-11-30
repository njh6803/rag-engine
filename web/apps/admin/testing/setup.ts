// 화면 시험의 격리. 시험마다 그린 것을 걷고, MSW 가 받은 응답 틀을 되돌린다.
//
// 처리하지 않은 요청은 에러다. MSW 의 "error" 전략은 그 요청을 네트워크 오류로 끝내고 콘솔에 찍기만 해서, 화면이
// 그것을 "서버에 닿지 못했다"로 보이면 시험은 초록일 수 있다. 그래서 사건으로 받아 적고 시험이 끝날 때 비어
// 있는지 본다. 화면이 부르지 말아야 할 경로를 부르면 그 시험이 빨갛다.

import { cleanup } from "@testing-library/react";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, expect } from "vitest";

export const network = setupServer();
const unhandled: string[] = [];

beforeAll(() => {
  network.events.on("request:unhandled", ({ request }) => {
    unhandled.push(`${request.method} ${request.url}`);
  });
  network.listen({ onUnhandledFrame: "error" });
});

afterEach(() => {
  cleanup();
  network.resetHandlers();
  expect(unhandled.splice(0), "처리하지 않은 요청이 있다").toEqual([]);
});

afterAll(() => {
  network.close();
});
