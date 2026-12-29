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

describe("값을 직접 두기", () => {
  test("둔 값을 다음 읽기를 기다리지 않고 보이고, 읽기를 더 보내지 않는다", async () => {
    const read = reads(IDLE);
    const { result } = mount(read);
    await elapse(0);

    act(() => {
      result.current.set(BUSY);
    });
    await elapse(0);

    expect(result.current.data).toEqual(BUSY);
    expect(read).toHaveBeenCalledTimes(1);
  });

  test("둔 값에 도는 것이 있으면 5초 뒤 다시 읽어 서버의 값으로 바로잡는다", async () => {
    const read = reads(IDLE);
    const { result } = mount(read);
    await elapse(0);
    act(() => {
      result.current.set(BUSY);
    });
    await elapse(0);

    await elapse(FAST_INTERVAL_MS);

    expect(read).toHaveBeenCalledTimes(2);
    expect(result.current.data).toEqual(IDLE);
  });

  test("읽기가 도는 중에 둔 값을 그 읽기의 결과가 덮지 못한다", async () => {
    let finish: (snapshot: Snapshot) => void = () => undefined;
    let calls = 0;
    const read = vi.fn((): Promise<Snapshot> => {
      calls += 1;
      if (calls === 1) {
        return Promise.resolve(IDLE);
      }
      return new Promise<Snapshot>((resolve) => {
        finish = resolve;
      });
    });
    const { result } = mount(read);
    await elapse(0);
    await elapse(SLOW_INTERVAL_MS);
    expect(read).toHaveBeenCalledTimes(2);

    act(() => {
      result.current.set(BUSY);
    });
    await elapse(0);
    finish(IDLE);
    await elapse(0);

    expect(result.current.data).toEqual(BUSY);
  });

  test("값을 두면 이어지던 실패는 걷힌다", async () => {
    const { result } = mount(reads(IDLE, new Error("끊김")));
    await elapse(0);
    await elapse(SLOW_INTERVAL_MS);
    expect(result.current.failure).not.toBeNull();

    act(() => {
      result.current.set(IDLE);
    });
    await elapse(0);

    expect(result.current.failure).toBeNull();
    expect(result.current.data).toEqual(IDLE);
  });

  test("다시 읽기와 값 두기 함수는 그릴 때마다 바뀌지 않는다", async () => {
    const { result, rerender } = mount(reads(IDLE));
    await elapse(0);
    const { refresh, set } = result.current;

    rerender();

    expect(result.current.refresh).toBe(refresh);
    expect(result.current.set).toBe(set);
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

  test("화면이 다른 까닭으로 다시 그려져도 30초 간격이 처음으로 돌아가지 않는다", async () => {
    const read = reads(IDLE);
    const { rerender } = mount(read);
    await elapse(0);

    // 20초마다 다시 그린다. 그릴 때마다 간격이 처음부터 다시 시작하면 30초에 닿지 못한다.
    for (let step = 0; step < 3; step += 1) {
      await elapse(20_000);
      rerender();
    }

    expect(read).toHaveBeenCalledTimes(3);
  });

  test("한 화면에서 둘을 읽으면 5초마다 읽는 쪽이 있어도 다른 쪽은 30초마다 읽는다", async () => {
    // 5초마다 읽는 쪽은 읽을 때마다 값이 달라 화면을 다시 그린다.
    let turn = 0;
    const busyRead = vi.fn((): Promise<Snapshot> => {
      turn += 1;
      return Promise.resolve({ running: true, label: String(turn) });
    });
    const idleRead = reads(IDLE);
    const busy = (snapshot: Snapshot): boolean => snapshot.running;
    renderHook(
      () => ({
        first: usePolledRead(["first"], busyRead, { busy }),
        second: usePolledRead(["second"], idleRead, { busy }),
      }),
      { wrapper },
    );
    await elapse(0);

    for (let step = 0; step < 12; step += 1) {
      await elapse(FAST_INTERVAL_MS);
    }

    expect(busyRead).toHaveBeenCalledTimes(13);
    expect(idleRead).toHaveBeenCalledTimes(3);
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

describe("스스로 다시 읽지 않는 읽기(manual)", () => {
  function mountManual(read: () => Promise<Snapshot>) {
    return renderHook(() => usePolledRead(["manual"], read, { manual: true }), { wrapper });
  }

  test("처음 한 번만 읽고 간격이 지나도 다시 읽지 않는다", async () => {
    const read = reads(IDLE);
    const { result } = mountManual(read);
    await elapse(0);
    expect(result.current.data).toEqual(IDLE);

    await elapse(SLOW_INTERVAL_MS * 3);

    expect(read).toHaveBeenCalledTimes(1);
  });

  test("탭이 가려졌다 다시 보여도 다시 읽지 않는다", async () => {
    const read = reads(IDLE);
    mountManual(read);
    await elapse(0);
    await elapse(3_000);

    setVisibility("hidden");
    await elapse(1_000);
    setVisibility("visible");
    await elapse(0);

    expect(read).toHaveBeenCalledTimes(1);
  });

  test("연결이 끊겼다 돌아와도 다시 읽지 않는다", async () => {
    const read = reads(IDLE);
    mountManual(read);
    await elapse(0);
    await elapse(3_000);

    act(() => {
      window.dispatchEvent(new Event("offline"));
      window.dispatchEvent(new Event("online"));
    });
    await elapse(0);

    expect(read).toHaveBeenCalledTimes(1);
  });

  test("새로 고침을 부르면 그때 읽는다", async () => {
    const read = reads(IDLE, BUSY);
    const { result } = mountManual(read);
    await elapse(0);
    await elapse(3_000);

    act(() => {
      result.current.refresh();
    });
    await elapse(0);

    expect(read).toHaveBeenCalledTimes(2);
    expect(result.current.data).toEqual(BUSY);
  });

  test("도는 것이 있어도 5초마다 읽지 않는다", async () => {
    const read = reads(BUSY);
    renderHook(
      () =>
        usePolledRead(["manual-busy"], read, {
          manual: true,
          busy: (snapshot: Snapshot) => snapshot.running,
        }),
      { wrapper },
    );
    await elapse(0);

    await elapse(FAST_INTERVAL_MS * 4);

    expect(read).toHaveBeenCalledTimes(1);
  });
});

describe("읽기를 켜고 끄기(enabled)", () => {
  test("끄면 읽지 않고, 켜면 그때 읽는다", async () => {
    const read = reads(IDLE);
    const { result, rerender } = renderHook(
      ({ enabled }: { readonly enabled: boolean }) =>
        usePolledRead(["gated"], read, { manual: true, enabled }),
      { wrapper, initialProps: { enabled: false } },
    );
    await elapse(0);
    await elapse(SLOW_INTERVAL_MS);
    expect(read).not.toHaveBeenCalled();
    expect(result.current.data).toBeUndefined();

    rerender({ enabled: true });
    await elapse(0);

    expect(read).toHaveBeenCalledTimes(1);
    expect(result.current.data).toEqual(IDLE);
  });
});

describe("키가 바뀔 때", () => {
  test("앞 키에서 읽은 값은 새 키의 것처럼 남지 않는다", async () => {
    const first: Snapshot = { running: false, label: "첫째 질의" };
    const second: Snapshot = { running: false, label: "둘째 질의" };
    let release: (value: Snapshot) => void = () => undefined;
    const held = new Promise<Snapshot>((resolve) => {
      release = resolve;
    });
    const read = (key: string): Promise<Snapshot> => (key === "a" ? Promise.resolve(first) : held);
    const { result, rerender } = renderHook(
      ({ key }: { readonly key: string }) => usePolledRead(["keyed", key], () => read(key)),
      { wrapper, initialProps: { key: "a" } },
    );
    await elapse(0);
    expect(result.current.data).toEqual(first);

    rerender({ key: "b" });
    await elapse(0);

    // 새 키의 읽기가 끝나기 전에는 앞 키의 값을 보이지 않는다.
    expect(result.current.data).toBeUndefined();
    expect(result.current.readAt).toBeNull();

    release(second);
    await elapse(0);

    expect(result.current.data).toEqual(second);
  });

  test("읽어 둔 키로 곧바로 돌아오면 다시 읽지 않아도 그 값이 보인다", async () => {
    const values: Record<string, Snapshot> = {
      a: { running: false, label: "첫째 질의" },
      b: { running: false, label: "둘째 질의" },
    };
    const read = vi.fn((key: string): Promise<Snapshot> => {
      const value = values[key];
      return value === undefined ? Promise.reject(new Error("모르는 키")) : Promise.resolve(value);
    });
    const { result, rerender } = renderHook(
      ({ key }: { readonly key: string }) => usePolledRead(["back", key], () => read(key)),
      { wrapper, initialProps: { key: "a" } },
    );
    await elapse(0);
    rerender({ key: "b" });
    await elapse(0);
    expect(result.current.data).toEqual(values.b);

    // SWR 은 겹친 읽기를 2초 동안 하나로 묶으므로 이 돌아옴은 새 읽기를 만들지 않는다.
    rerender({ key: "a" });
    await elapse(0);

    expect(result.current.data).toEqual(values.a);
    expect(result.current.readAt).not.toBeNull();
    expect(read).toHaveBeenCalledTimes(2);
  });

  test("읽어 둔 키로 돌아와 다시 읽다 실패해도 그 키의 마지막 값은 남는다", async () => {
    const first: Snapshot = { running: false, label: "첫째 질의" };
    const second: Snapshot = { running: false, label: "둘째 질의" };
    let readsOfA = 0;
    const read = (key: string): Promise<Snapshot> => {
      if (key !== "a") {
        return Promise.resolve(second);
      }
      readsOfA += 1;
      return readsOfA === 1 ? Promise.resolve(first) : Promise.reject(new Error("끊김"));
    };
    const { result, rerender } = renderHook(
      ({ key }: { readonly key: string }) => usePolledRead(["back-failure", key], () => read(key)),
      { wrapper, initialProps: { key: "a" } },
    );
    await elapse(0);
    rerender({ key: "b" });
    await elapse(0);
    // 겹친 읽기를 묶는 시간(2초)이 지나야 돌아올 때 다시 읽는다.
    await elapse(3_000);

    // 읽어 둔 값이 있는 키로 돌아오면 SWR 은 다시 읽기를 다음 그림 틱(가짜 시계에서는 16ms)으로 미룬다.
    rerender({ key: "a" });
    await elapse(50);

    expect(readsOfA).toBe(2);
    expect(result.current.failure).not.toBeNull();
    expect(result.current.data).toEqual(first);
  });

  test("실패하던 키를 떠났다 돌아와도 실패가 시작된 때는 처음 그대로다", async () => {
    const started = new Date();
    let attempt = 0;
    // SWR 은 내용이 같은 결과로는 캐시를 새로 쓰지 않는다(시각과 오류 객체의 값은 같게 본다). 둘째 실패가 캐시에 남으려면 내용이
    // 달라야 하므로 시도 번호를 오류에 단다. 서버가 처음엔 끊기고 다음엔 오류를 내는 것처럼 실패의 모양이 바뀌는 경우다.
    const read = (key: string): Promise<Snapshot> => {
      if (key !== "a") {
        return Promise.resolve(IDLE);
      }
      attempt += 1;
      return Promise.reject(Object.assign(new Error("끊김"), { attempt }));
    };
    const { result, rerender } = renderHook(
      ({ key }: { readonly key: string }) => usePolledRead(["round-trip", key], () => read(key)),
      { wrapper, initialProps: { key: "a" } },
    );
    await elapse(0);
    // 같은 키에서 한 번 더 실패한다. 캐시에는 이 둘째 실패가 남는다.
    await elapse(SLOW_INTERVAL_MS);
    expect(result.current.failure?.since).toEqual(started);

    // 다른 키를 읽어 성공해도 그 키의 성공은 실패하던 키의 실패를 지우지 않는다.
    rerender({ key: "b" });
    await elapse(0);
    expect(result.current.failure).toBeNull();
    await elapse(3_000);
    rerender({ key: "a" });
    await elapse(50);
    expect(result.current.failure?.since).toEqual(started);
  });

  test("앞 키에서 시작된 실패는 새 키의 실패처럼 남지 않는다", async () => {
    const { result, rerender } = renderHook(
      ({ key }: { readonly key: string }) =>
        usePolledRead(["keyed-failure", key], () =>
          key === "a" ? Promise.reject(new Error("끊김")) : new Promise<Snapshot>(() => undefined),
        ),
      { wrapper, initialProps: { key: "a" } },
    );
    await elapse(0);
    expect(result.current.failure).not.toBeNull();

    rerender({ key: "b" });
    await elapse(0);

    expect(result.current.failure).toBeNull();
  });
});
