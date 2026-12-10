// 일정 미리 보기 훅(티켓 14). 입력이 멈춘 뒤에만 서버에 한 번 묻고, 다섯 칸이 아니면 묻지 않고 칸 수를 알리며, 서버가
// `invalid_schedule` 로 거절하면 그 글을 돌려주는지 가짜 시계로 본다. 훅은 요청 함수를 받으므로 서버 없이 시험한다.

import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import type { BackupSchedulePreview } from "../../../api/backups";
import { RequestFailure } from "../../../api/failure";
import { PREVIEW_DELAY_MS, useSchedulePreview } from "./preview";

const THREE: BackupSchedulePreview = {
  next_runs: ["2026-12-07T17:00:00Z", "2026-12-08T17:00:00Z", "2026-12-09T17:00:00Z"],
  timezone: "Asia/Seoul",
};

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

/** 시계를 `ms` 만큼 돌리고 그 사이 끝난 요청의 결과까지 반영한다. */
async function wait(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

function invalidSchedule(message: string): RequestFailure {
  return new RequestFailure(422, {
    type: "about:blank",
    title: "입력이 맞지 않습니다",
    status: 422,
    code: "validation_error",
    request_id: "req-1",
    errors: [{ loc: ["body", "schedule"], msg: message, type: "invalid_schedule" }],
  });
}

describe("입력이 멈춘 뒤에만 묻는다", () => {
  test("창이 열릴 때 이미 정해진 일정은 기다리지 않고 한 번 묻는다", async () => {
    const ask = vi.fn(() => Promise.resolve(THREE));
    const { result } = renderHook(() => useSchedulePreview("0 2 * * *", ask));

    expect(result.current).toEqual({ kind: "loading" });
    await wait(0);

    expect(ask).toHaveBeenCalledTimes(1);
    expect(ask).toHaveBeenCalledWith("0 2 * * *");
    expect(result.current).toEqual({
      kind: "ready",
      runs: THREE.next_runs,
      timezone: "Asia/Seoul",
    });
  });

  test("값을 바꾸면 지연 시간이 다 지나야 묻는다", async () => {
    const ask = vi.fn(() => Promise.resolve(THREE));
    const { rerender } = renderHook(({ expression }) => useSchedulePreview(expression, ask), {
      initialProps: { expression: "0 2 * * *" },
    });
    await wait(0);
    expect(ask).toHaveBeenCalledTimes(1);

    rerender({ expression: "0 5 * * *" });
    await wait(PREVIEW_DELAY_MS - 1);
    expect(ask).toHaveBeenCalledTimes(1);

    await wait(1);
    expect(ask).toHaveBeenCalledTimes(2);
    expect(ask).toHaveBeenLastCalledWith("0 5 * * *");
  });

  test("글자를 이어 치는 동안에는 묻지 않고 멈춘 값으로 한 번만 묻는다", async () => {
    const ask = vi.fn(() => Promise.resolve(THREE));
    const { result, rerender } = renderHook(
      ({ expression }) => useSchedulePreview(expression, ask),
      { initialProps: { expression: "0 2 * * *" } },
    );
    await wait(PREVIEW_DELAY_MS);
    expect(ask).toHaveBeenCalledTimes(1);

    rerender({ expression: "0 3 * * *" });
    await wait(PREVIEW_DELAY_MS - 100);
    rerender({ expression: "0 4 * * *" });
    await wait(PREVIEW_DELAY_MS - 100);
    expect(ask).toHaveBeenCalledTimes(1);

    await wait(100);
    expect(ask).toHaveBeenCalledTimes(2);
    expect(ask).toHaveBeenLastCalledWith("0 4 * * *");
    expect(result.current.kind).toBe("ready");
  });

  test("요청 함수가 바뀌어 다시 그려도 같은 표현식을 다시 묻지 않는다", async () => {
    const first = vi.fn(() => Promise.resolve(THREE));
    const second = vi.fn(() => Promise.resolve(THREE));
    const { rerender } = renderHook(({ ask }) => useSchedulePreview("0 2 * * *", ask), {
      initialProps: { ask: first },
    });
    await wait(PREVIEW_DELAY_MS);

    rerender({ ask: second });
    await wait(PREVIEW_DELAY_MS);

    expect(first).toHaveBeenCalledTimes(1);
    expect(second).not.toHaveBeenCalled();
  });

  test("앞 요청의 답이 늦게 와도 지금 표현식의 답을 덮지 않는다", async () => {
    const answers = new Map<string, (value: BackupSchedulePreview) => void>();
    const ask = vi.fn(
      (expression: string) =>
        new Promise<BackupSchedulePreview>((resolve) => {
          answers.set(expression, resolve);
        }),
    );
    const { result, rerender } = renderHook(
      ({ expression }) => useSchedulePreview(expression, ask),
      { initialProps: { expression: "0 2 * * *" } },
    );
    await wait(PREVIEW_DELAY_MS);
    rerender({ expression: "0 3 * * *" });
    await wait(PREVIEW_DELAY_MS);

    await act(async () => {
      answers.get("0 3 * * *")?.({ ...THREE, next_runs: ["2026-12-07T18:00:00Z"] });
      await Promise.resolve();
    });
    await act(async () => {
      answers.get("0 2 * * *")?.(THREE);
      await Promise.resolve();
    });

    expect(result.current).toEqual({
      kind: "ready",
      runs: ["2026-12-07T18:00:00Z"],
      timezone: "Asia/Seoul",
    });
  });
});

describe("서버에 묻지 않는 때", () => {
  test("다섯 칸이 아니면 묻지 않고 칸 수를 알린다", async () => {
    const ask = vi.fn(() => Promise.resolve(THREE));
    const { result } = renderHook(() => useSchedulePreview("0 4 1 *", ask));

    await wait(PREVIEW_DELAY_MS * 2);

    expect(ask).not.toHaveBeenCalled();
    expect(result.current).toEqual({
      kind: "rejected",
      message: "다섯 칸이어야 합니다. 지금은 네 칸입니다.",
    });
  });

  test("비어 있으면 묻지 않고 아무것도 보이지 않는다", async () => {
    const ask = vi.fn(() => Promise.resolve(THREE));
    const { result } = renderHook(() => useSchedulePreview("  ", ask));

    await wait(PREVIEW_DELAY_MS * 2);

    expect(ask).not.toHaveBeenCalled();
    expect(result.current).toEqual({ kind: "idle" });
  });
});

describe("서버가 거절하거나 닿지 못했다", () => {
  test("invalid_schedule 이면 서버가 쓴 글을 돌려준다", async () => {
    const ask = vi.fn(() => Promise.reject(invalidSchedule("분 칸의 값이 범위를 벗어났다")));
    const { result } = renderHook(() => useSchedulePreview("99 2 * * *", ask));

    await wait(PREVIEW_DELAY_MS);

    expect(result.current).toEqual({ kind: "rejected", message: "분 칸의 값이 범위를 벗어났다" });
  });

  test("그 밖의 실패는 실패 값을 그대로 돌려준다", async () => {
    const failure = new RequestFailure(null, null);
    const ask = vi.fn(() => Promise.reject(failure));
    const { result } = renderHook(() => useSchedulePreview("0 2 * * *", ask));

    await wait(PREVIEW_DELAY_MS);

    expect(result.current).toEqual({ kind: "failed", failure });
  });

  test("일정 칸을 가리켜도 invalid_schedule 이 아닌 거절은 서버의 글로 보이지 않는다", async () => {
    const failure = new RequestFailure(422, {
      type: "about:blank",
      title: "입력이 맞지 않습니다",
      status: 422,
      code: "validation_error",
      request_id: "req-2",
      errors: [
        { loc: ["body", "schedule"], msg: "Input should be a valid string", type: "string_type" },
      ],
    });
    const ask = vi.fn(() => Promise.reject(failure));
    const { result } = renderHook(() => useSchedulePreview("0 2 * * *", ask));

    await wait(PREVIEW_DELAY_MS);

    expect(result.current).toEqual({ kind: "failed", failure });
  });
});

describe("표현식이 바뀐 뒤", () => {
  test("고친 직후에는 지연 시간이 지나기 전이어도 앞 표현식의 답을 보이지 않는다", async () => {
    const ask = vi.fn(() => Promise.resolve(THREE));
    const { result, rerender } = renderHook(
      ({ expression }) => useSchedulePreview(expression, ask),
      { initialProps: { expression: "0 2 * * *" } },
    );
    await wait(PREVIEW_DELAY_MS);
    expect(result.current.kind).toBe("ready");

    rerender({ expression: "0 5 * * *" });

    expect(result.current).toEqual({ kind: "loading" });

    rerender({ expression: "" });

    expect(result.current).toEqual({ kind: "idle" });
  });

  test("비어 있던 칸에 적기 시작하면 지연 시간이 지나기 전이어도 불러오는 중이다", () => {
    const ask = vi.fn(() => Promise.resolve(THREE));
    const { result, rerender } = renderHook(
      ({ expression }) => useSchedulePreview(expression, ask),
      { initialProps: { expression: "" } },
    );
    expect(result.current).toEqual({ kind: "idle" });

    rerender({ expression: "0 5 * * *" });

    expect(result.current).toEqual({ kind: "loading" });
  });

  test("새 답이 오기 전에는 앞 표현식의 답을 보이지 않고 불러오는 중이다", async () => {
    const ask = vi
      .fn<(expression: string) => Promise<BackupSchedulePreview>>()
      .mockResolvedValueOnce(THREE)
      .mockImplementation(() => new Promise<BackupSchedulePreview>(() => undefined));
    const { result, rerender } = renderHook(
      ({ expression }) => useSchedulePreview(expression, ask),
      { initialProps: { expression: "0 2 * * *" } },
    );
    await wait(PREVIEW_DELAY_MS);
    expect(result.current.kind).toBe("ready");

    rerender({ expression: "0 5 * * *" });
    await wait(PREVIEW_DELAY_MS);

    expect(ask).toHaveBeenCalledTimes(2);
    expect(result.current).toEqual({ kind: "loading" });
  });
});
