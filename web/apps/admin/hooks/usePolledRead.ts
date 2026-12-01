// 화면이 서버의 값을 정해진 간격으로 다시 읽는 자리(admin 명세 "화면"). 읽는 간격은 30초이고, 보고 있는 화면에 도는 것이
// 있으면 5초다. 탭이 가려지면 읽기를 멈추고, 다시 보이면 바로 한 번 읽는다. 읽기가 실패하면 마지막으로 읽은 값을 그대로 둔 채
// 실패가 시작된 때를 알려 화면이 알림을 그리게 한다.
//
// SWR 은 읽기 함수가 던지면 그 실패가 걷힐 때까지 주기 읽기를 건너뛴다. 서버가 잠깐 끊겼다가 돌아와도 화면이 저절로 되돌아오지
// 않는다는 뜻이다(agent-os 의 관리 화면에서 본 동작이고 이 저장소에서 따로 재지는 않았다). 그래서 읽기 함수가 던지지 않고
// 성공과 실패를 값으로 돌려주게 감싼다. SWR 에게는 언제나 성공한 읽기다.

import { useState } from "react";
import useSWR from "swr";

/** 다시 읽는 간격. */
export const SLOW_INTERVAL_MS = 30_000;
/** 보고 있는 화면에 도는 것이 있을 때의 간격. */
export const FAST_INTERVAL_MS = 5_000;

type Outcome<T> =
  { readonly ok: true; readonly data: T } | { readonly ok: false; readonly error: unknown };

export interface PolledRead<T> {
  /** 마지막으로 읽은 값. 한 번도 읽지 못했으면 undefined 다. 실패해도 지우지 않는다. */
  readonly data: T | undefined;
  /** 마지막으로 읽은 때. 한 번도 읽지 못했으면 null 이다. */
  readonly readAt: Date | null;
  /** 읽기가 실패하는 중이면 그 시작과 마지막 실패의 까닭. 읽히면 null 이다. */
  readonly failure: { readonly since: Date; readonly error: unknown } | null;
  /** 읽는 중이다(첫 읽기와 다시 읽기 모두). */
  readonly isValidating: boolean;
  /** 지금 바로 다시 읽는다. */
  readonly refresh: () => void;
}

interface PolledReadOptions<T> {
  /** 읽은 값에 도는 것이 있는가. 참이면 5초마다 읽는다. */
  readonly busy?: (data: T) => boolean;
}

async function settle<T>(read: () => Promise<T>): Promise<Outcome<T>> {
  try {
    return { ok: true, data: await read() };
  } catch (error: unknown) {
    return { ok: false, error };
  }
}

/** 읽기 함수 하나를 주기로 읽는다. 키는 SWR 의 키이고, 같은 키를 두 곳에서 이 훅으로 읽지 않는다. */
export function usePolledRead<T>(
  key: readonly unknown[],
  read: () => Promise<T>,
  { busy }: PolledReadOptions<T> = {},
): PolledRead<T> {
  const [last, setLast] = useState<{ readonly data: T; readonly at: Date } | null>(null);
  const [failure, setFailure] = useState<PolledRead<T>["failure"]>(null);
  const { isValidating, mutate } = useSWR(key, () => settle(read), {
    // 가려진 탭은 읽지 않고, 다시 보이면 포커스 읽기가 바로 한 번 읽는다. SWR 은 포커스 읽기를 5초에 한 번으로 묶는 것이
    // 기본이라, 짧게 가렸다 돌아오면 읽지 않는다. 0 으로 풀어 돌아올 때마다 읽는다(방금 읽은 2초 안은 SWR 이 겹침으로 거른다).
    revalidateOnFocus: true,
    focusThrottleInterval: 0,
    refreshWhenHidden: false,
    refreshInterval: (latest) => {
      const shown = latest?.ok === true ? latest.data : last?.data;
      return shown !== undefined && busy?.(shown) === true ? FAST_INTERVAL_MS : SLOW_INTERVAL_MS;
    },
    onSuccess: (outcome) => {
      if (outcome.ok) {
        setLast({ data: outcome.data, at: new Date() });
        setFailure(null);
      } else {
        setFailure((current) => ({ since: current?.since ?? new Date(), error: outcome.error }));
      }
    },
  });
  return {
    data: last?.data,
    readAt: last?.at ?? null,
    failure,
    isValidating,
    refresh: () => {
      void mutate();
    },
  };
}

/** 시각을 `19:38` 꼴로 쓴다(화면 시간대). */
export function clockOf(at: Date): string {
  const two = (value: number): string => String(value).padStart(2, "0");
  return `${two(at.getHours())}:${two(at.getMinutes())}`;
}
