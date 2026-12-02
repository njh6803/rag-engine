// 정해진 간격으로 다시 읽는 훅(admin 명세 "화면"). 간격은 30초이고, 도는 것이 있으면 5초다. 탭이 가려지면 멈추고 다시 보이면 바로
// 한 번 읽는다. 읽기가 실패하면 마지막 값을 둔 채 실패가 시작된 때를 알리고, 실패가 걷히면 저절로 되돌아온다. 시간은 가짜 시계가
// 흘린다. 서버는 쓰지 않고 읽기 함수를 직접 준다.

import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { SWRConfig } from "swr";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { FAST_INTERVAL_MS, SLOW_INTERVAL_MS, usePolledRead } from "./usePolledRead";

interface Snapshot {
  readonly running: boolean;
  readonly label: string;
}

function wrapper({ children }: { readonly children: ReactNode }) {
  return <SWRConfig value={{ provider: () => new Map() }}>{children}</SWRConfig>;
}

/** 부를 때마다 `replies` 의 다음 답을 돌려주는(실패는 던지는) 읽기 함수. 끝을 넘으면 마지막 답을 되풀이한다. */
function reads(...replies: (Snapshot | Error)[]) {
  let calls = 0;
  return vi.fn((): Promise<Snapshot> => {
    const reply = replies[Math.min(calls, replies.length - 1)];
    calls += 1;
    if (reply === undefined || reply instanceof Error) {
      return Promise.reject(reply ?? new Error("답이 없다"));
    }
    return Promise.resolve(reply);
  });
}

function mount(read: () => Promise<Snapshot>) {
  return renderHook(
    () => usePolledRead(["test"], read, { busy: (snapshot: Snapshot) => snapshot.running }),
    { wrapper },
  );
}

/** 시간을 흘리고 그 사이에 끝난 읽기와 그림이 반영되길 기다린다. */
async function elapse(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}

function setVisibility(state: "visible" | "hidden"): void {
  Object.defineProperty(document, "visibilityState", { value: state, configurable: true });
  document.dispatchEvent(new Event("visibilitychange"));
}

const IDLE: Snapshot = { running: false, label: "한가함" };
const BUSY: Snapshot = { running: true, label: "도는 중" };

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(2026, 11, 2, 19, 38, 10));
});

afterEach(() => {
  setVisibility("visible");
  vi.useRealTimers();
});

describe("처음 읽기", () => {
  test("값과 읽은 때를 알린다", async () => {
    const { result } = mount(reads(IDLE));

    await elapse(0);

    expect(result.current.data).toEqual(IDLE);
    expect(result.current.readAt).toEqual(new Date(2026, 11, 2, 19, 38, 10));
    expect(result.current.failure).toBeNull();
  });

  test("읽기 전에는 값도 실패도 없다", () => {
    const { result } = mount(reads(IDLE));

    expect(result.current.data).toBeUndefined();
    expect(result.current.readAt).toBeNull();
    expect(result.current.failure).toBeNull();
  });
});

describe("화면을 옮겨 다시 서는 훅", () => {
  test("방금 읽어 둔 값이 캐시에 있으면 읽기를 합쳐도 그 값을 바로 보인다", async () => {
    // 같은 캐시를 두 번의 마운트가 나눠 쓴다. 화면을 옮기면 훅이 새로 서고, 2초 안의 같은 읽기는 SWR 이 합쳐 `onSuccess` 가
    // 다시 불리지 않는다. 그래도 값이 비지 않아야 한다.
    const cache = new Map();
    const read = reads(IDLE);
    const shared = ({ children }: { readonly children: ReactNode }) => (
      <SWRConfig value={{ provider: () => cache }}>{children}</SWRConfig>
    );
    const first = renderHook(() => usePolledRead(["test"], read), { wrapper: shared });
    await elapse(0);
    expect(first.result.current.data).toEqual(IDLE);
    first.unmount();

    await elapse(500);
    const second = renderHook(() => usePolledRead(["test"], read), { wrapper: shared });
    await elapse(0);

    expect(second.result.current.data).toEqual(IDLE);
    expect(second.result.current.readAt).toEqual(new Date(2026, 11, 2, 19, 38, 10));
    expect(second.result.current.failure).toBeNull();
  });

  test("방금 읽기가 실패한 채 캐시에 있어도 실패를 바로 알린다", async () => {
    const cache = new Map();
    const read = reads(new Error("끊김"));
    const shared = ({ children }: { readonly children: ReactNode }) => (
      <SWRConfig value={{ provider: () => cache }}>{children}</SWRConfig>
    );
    const first = renderHook(() => usePolledRead(["test"], read), { wrapper: shared });
    await elapse(0);
    first.unmount();

    await elapse(500);
    const second = renderHook(() => usePolledRead(["test"], read), { wrapper: shared });
    await elapse(0);

    expect(second.result.current.failure?.error).toEqual(new Error("끊김"));
    expect(second.result.current.data).toBeUndefined();
  });

  test("캐시에서 되살린 값은 다시 선 뒤 첫 읽기가 실패해도 지워지지 않는다", async () => {
    const cache = new Map();
    const read = reads(IDLE, new Error("끊김"));
    const shared = ({ children }: { readonly children: ReactNode }) => (
      <SWRConfig value={{ provider: () => cache }}>{children}</SWRConfig>
    );
    const first = renderHook(() => usePolledRead(["test"], read), { wrapper: shared });
    await elapse(0);
    first.unmount();

    await elapse(500);
    const second = renderHook(() => usePolledRead(["test"], read), { wrapper: shared });
    await elapse(0);
    await elapse(SLOW_INTERVAL_MS);

    expect(read).toHaveBeenCalledTimes(2);
    expect(second.result.current.data).toEqual(IDLE);
    expect(second.result.current.failure).not.toBeNull();
  });

  test("캐시에서 되살린 실패가 이어지면 실패가 시작된 때는 되살린 때 그대로다", async () => {
    const cache = new Map();
    const read = reads(new Error("첫 실패"), new Error("다음 실패"));
    const shared = ({ children }: { readonly children: ReactNode }) => (
      <SWRConfig value={{ provider: () => cache }}>{children}</SWRConfig>
    );
    const first = renderHook(() => usePolledRead(["test"], read), { wrapper: shared });
    await elapse(0);
    first.unmount();

    await elapse(500);
    const second = renderHook(() => usePolledRead(["test"], read), { wrapper: shared });
    await elapse(0);
    const since = second.result.current.failure?.since;
    expect(since).toEqual(new Date(2026, 11, 2, 19, 38, 10));

    await elapse(SLOW_INTERVAL_MS);

    expect(read).toHaveBeenCalledTimes(2);
    expect(second.result.current.failure?.since).toEqual(since);
    const error = second.result.current.failure?.error;
    expect(error instanceof Error && error.message).toBe("다음 실패");
  });
});

describe("다시 읽는 간격", () => {
  test("도는 것이 없으면 30초마다 읽는다", async () => {
    const read = reads(IDLE);
    mount(read);
    await elapse(0);
    expect(read).toHaveBeenCalledTimes(1);

    await elapse(SLOW_INTERVAL_MS - 1);
    expect(read).toHaveBeenCalledTimes(1);

    await elapse(1);
    expect(read).toHaveBeenCalledTimes(2);

    await elapse(SLOW_INTERVAL_MS);
    expect(read).toHaveBeenCalledTimes(3);
  });

  test("도는 것이 있으면 5초마다 읽고, 다 돌았으면 30초로 되돌아온다", async () => {
    const read = reads(BUSY, BUSY, IDLE);
    mount(read);
    await elapse(0);
    expect(read).toHaveBeenCalledTimes(1);

    await elapse(FAST_INTERVAL_MS);
    expect(read).toHaveBeenCalledTimes(2);

    await elapse(FAST_INTERVAL_MS);
    expect(read).toHaveBeenCalledTimes(3);

    // 셋째 답이 한가했으므로 다음 읽기는 30초 뒤다.
    await elapse(FAST_INTERVAL_MS * 2);
    expect(read).toHaveBeenCalledTimes(3);
    await elapse(SLOW_INTERVAL_MS - FAST_INTERVAL_MS * 2);
    expect(read).toHaveBeenCalledTimes(4);
  });
});

describe("탭이 가려지면", () => {
  test("읽기를 멈추고, 다시 보이면 바로 한 번 읽는다", async () => {
    const read = reads(IDLE);
    mount(read);
    await elapse(0);

    setVisibility("hidden");
    await elapse(SLOW_INTERVAL_MS * 3);
    expect(read).toHaveBeenCalledTimes(1);

    setVisibility("visible");
    await elapse(0);
    expect(read).toHaveBeenCalledTimes(2);
  });

  test("가려진 지 5초가 안 돼도 다시 보이면 바로 한 번 읽는다", async () => {
    const read = reads(IDLE);
    mount(read);
    await elapse(500);

    setVisibility("hidden");
    await elapse(2_000);
    setVisibility("visible");
    await elapse(0);

    expect(read).toHaveBeenCalledTimes(2);
  });
});

describe("읽기가 실패하면", () => {
  test("마지막 값을 그대로 두고 실패가 시작된 때와 까닭을 알린다", async () => {
    const down = new TypeError("fetch failed");
    const { result } = mount(reads(IDLE, down));
    await elapse(0);
    const firstReadAt = result.current.readAt;

    vi.setSystemTime(new Date(2026, 11, 2, 19, 39, 5));
    await elapse(SLOW_INTERVAL_MS);

    expect(result.current.data).toEqual(IDLE);
    expect(result.current.readAt).toEqual(firstReadAt);
    expect(result.current.failure?.error).toBe(down);
    expect(result.current.failure?.since.getMinutes()).toBe(39);
  });

  test("실패가 이어지는 동안 실패가 시작된 때는 그대로다", async () => {
    const { result } = mount(reads(IDLE, new Error("첫 실패"), new Error("다음 실패")));
    await elapse(SLOW_INTERVAL_MS);
    const since = result.current.failure?.since;

    await elapse(SLOW_INTERVAL_MS);

    expect(result.current.failure?.since).toEqual(since);
    const error = result.current.failure?.error;
    expect(error instanceof Error && error.message).toBe("다음 실패");
  });

  test("실패해도 주기 읽기를 멈추지 않아, 서버가 돌아오면 저절로 되돌아온다", async () => {
    const { result } = mount(reads(IDLE, new Error("끊김"), BUSY));
    await elapse(SLOW_INTERVAL_MS);
    expect(result.current.failure).not.toBeNull();

    await elapse(SLOW_INTERVAL_MS);

    expect(result.current.failure).toBeNull();
    expect(result.current.data).toEqual(BUSY);
  });

  test("한 번도 읽지 못한 채 실패하면 값은 없고 실패만 있다", async () => {
    const { result } = mount(reads(new Error("처음부터 끊김")));

    await elapse(0);

    expect(result.current.data).toBeUndefined();
    expect(result.current.readAt).toBeNull();
    expect(result.current.failure).not.toBeNull();
  });
});

describe("새로 고침", () => {
  test("간격을 기다리지 않고 바로 읽는다", async () => {
    const read = reads(IDLE);
    const { result } = mount(read);
    await elapse(0);
    // 같은 때의 겹친 읽기를 하나로 묶는 시간(SWR 의 기본 2초)이 지난 뒤다.
    await elapse(3_000);
    expect(read).toHaveBeenCalledTimes(1);

    act(() => {
      result.current.refresh();
    });
    await elapse(0);

    expect(read).toHaveBeenCalledTimes(2);
  });
});
