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

/** 읽기 하나의 결과. `key` 는 그 읽기를 시작한 때의 SWR 키를 글로 쓴 것이다(키가 바뀐 뒤 늦게 끝난 읽기를 가르는 데 쓴다). */
type Outcome<T> =
  | { readonly ok: true; readonly key: string; readonly at: Date; readonly data: T }
  | { readonly ok: false; readonly key: string; readonly at: Date; readonly error: unknown };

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

async function settle<T>(key: string, read: () => Promise<T>): Promise<Outcome<T>> {
  try {
    const data = await read();
    return { ok: true, key, at: new Date(), data };
  } catch (error: unknown) {
    return { ok: false, key, at: new Date(), error };
  }
}

/**
 * 읽기 함수 하나를 주기로 읽는다. 키는 SWR 의 키이고, 같은 키를 두 곳에서 이 훅으로 읽지 않는다. 키가 바뀌면(문서 목록의
 * 거르기가 바뀐 때처럼) 앞 키에서 읽은 값과 실패는 새 키의 것으로 보이지 않는다. 새 키의 첫 읽기가 끝날 때까지 값은 없다.
 */
export function usePolledRead<T>(
  key: readonly unknown[],
  read: () => Promise<T>,
  { busy }: PolledReadOptions<T> = {},
): PolledRead<T> {
  const keyText = JSON.stringify(key);
  // 마지막으로 읽은 값은 키마다 둔다. 하나만 두면 A, B, 다시 A로 돌아와 A를 읽다 실패할 때 B의 값에 밀려 A의 값이 사라진다.
  // 키 수는 화면이 거른 조건과 쪽 수만큼이라 한 번 연 화면에서 크게 자라지 않는다.
  const [lastReads, setLasts] = useState<
    ReadonlyMap<string, { readonly data: T; readonly at: Date }>
  >(new Map());
  const [lastFailure, setFailure] = useState<{
    readonly key: string;
    readonly since: Date;
    readonly error: unknown;
  } | null>(null);
  const {
    data: cached,
    isValidating,
    mutate,
  } = useSWR(key, () => settle(keyText, read), {
    // 가려진 탭은 읽지 않고, 다시 보이면 포커스 읽기가 바로 한 번 읽는다. SWR 은 포커스 읽기를 5초에 한 번으로 묶는 것이
    // 기본이라, 짧게 가렸다 돌아오면 읽지 않는다. 0 으로 풀어 돌아올 때마다 읽는다(방금 읽은 2초 안은 SWR 이 겹침으로 거른다).
    revalidateOnFocus: true,
    focusThrottleInterval: 0,
    refreshWhenHidden: false,
    refreshInterval: (latest) => {
      const shown = latest?.ok === true ? latest.data : lastReads.get(keyText)?.data;
      return shown !== undefined && busy?.(shown) === true ? FAST_INTERVAL_MS : SLOW_INTERVAL_MS;
    },
    onSuccess: (outcome) => {
      if (outcome.ok) {
        setLasts((current) =>
          new Map(current).set(outcome.key, { data: outcome.data, at: outcome.at }),
        );
        setFailure(null);
      } else {
        setFailure((current) => ({
          key: outcome.key,
          since: current?.key === outcome.key ? current.since : outcome.at,
          error: outcome.error,
        }));
      }
    },
  });
  // 상태 두 개는 읽기가 끝날 때 채운다. SWR 은 겹친 읽기를 2초 동안 하나로 묶어, 읽어 둔 키로 곧바로 돌아오면 새 읽기도 끝남
  // 알림도 없다. 그때는 SWR 이 든 그 키의 마지막 결과를 그대로 쓴다.
  let last = lastReads.get(keyText) ?? null;
  let failure = lastFailure?.key === keyText ? lastFailure : null;
  if (last === null && failure === null && cached?.key === keyText) {
    if (cached.ok) {
      last = { data: cached.data, at: cached.at };
    } else {
      failure = { key: keyText, since: cached.at, error: cached.error };
    }
  }
  return {
    data: last?.data,
    readAt: last?.at ?? null,
    failure: failure === null ? null : { since: failure.since, error: failure.error },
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
