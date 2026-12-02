// 입력이 멈춘 뒤에 값을 넘기는 훅. 찾는 글을 칠 때마다 서버를 부르지 않게 한다. 시간은 가짜 시계가 흘린다.

import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { useDebouncedValue } from "./useDebouncedValue";

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
});

describe("useDebouncedValue", () => {
  test("값이 바뀐 뒤 정해진 시간 동안 더 바뀌지 않아야 새 값을 돌려준다", () => {
    const { result, rerender } = renderHook(({ value }) => useDebouncedValue(value, 300), {
      initialProps: { value: "가" },
    });

    rerender({ value: "가나" });
    act(() => {
      vi.advanceTimersByTime(299);
    });
    expect(result.current).toBe("가");

    act(() => {
      vi.advanceTimersByTime(1);
    });
    expect(result.current).toBe("가나");
  });

  test("함수 값도 부르지 않고 그대로 돌려준다", () => {
    const first = vi.fn(() => "처음");
    const second = vi.fn(() => "다음");
    const { result, rerender } = renderHook(({ value }) => useDebouncedValue(value, 300), {
      initialProps: { value: first },
    });
    expect(result.current).toBe(first);

    rerender({ value: second });
    act(() => {
      vi.advanceTimersByTime(300);
    });

    expect(result.current).toBe(second);
    expect(first).not.toHaveBeenCalled();
    expect(second).not.toHaveBeenCalled();
  });
});
