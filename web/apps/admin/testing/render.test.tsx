// renderPage 가 시험 화면에 깔아 두는 SWR 설정의 시험. 읽기가 실패하면 SWR 은 기본으로 몇 초 뒤에 스스로 다시 읽는다. 시험에서는
// 그 타이머가 시험 파일이 끝난 뒤에도 남아, 이미 사라진 `document` 를 읽다가 처리되지 않은 오류로 시험 전체를 빨갛게 만든 적이
// 있다(`SearchTestPage.test.tsx` 에서 시작된다고 찍힌 `ReferenceError: document is not defined`, PR #165 의 CI).

import { act } from "@testing-library/react";
import useSWR from "swr";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { renderPage } from "./render";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

test("읽기가 실패해도 시험 화면은 스스로 다시 읽지 않는다", async () => {
  const read = vi.fn((): Promise<string> => Promise.reject(new Error("읽지 못했다")));
  function Probe() {
    const { error } = useSWR<string, Error>(["render-test"], read);
    return <p>{error instanceof Error ? "실패" : "읽는 중"}</p>;
  }

  const view = renderPage(<Probe />);
  await act(async () => {
    await vi.advanceTimersByTimeAsync(0);
  });
  expect(view.getByText("실패")).toBeTruthy();

  // 다시 읽기의 간격은 5초에서 시작해 두 배씩 늘어난다. 이 안에 여러 번 읽었어야 할 시간이다.
  await act(async () => {
    await vi.advanceTimersByTimeAsync(120_000);
  });

  expect(read).toHaveBeenCalledTimes(1);
});
