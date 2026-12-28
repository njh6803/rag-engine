// 화면이 서버의 값을 정해진 간격으로 다시 읽는 자리(admin 명세 "화면"). 읽는 간격은 30초이고, 보고 있는 화면에 도는 것이
// 있으면 5초다. 탭이 가려지면 읽기를 멈추고, 다시 보이면 바로 한 번 읽는다. 읽기가 실패하면 마지막으로 읽은 값을 그대로 둔 채
// 실패가 시작된 때를 알려 화면이 알림을 그리게 한다.
//
// SWR 은 읽기 함수가 던지면 그 실패가 걷힐 때까지 주기 읽기를 건너뛴다. 서버가 잠깐 끊겼다가 돌아와도 화면이 저절로 되돌아오지
// 않는다는 뜻이다(agent-os 의 관리 화면에서 본 동작이고 이 저장소에서 따로 재지는 않았다). 그래서 읽기 함수가 던지지 않고
// 성공과 실패를 값으로 돌려주게 감싼다. SWR 에게는 언제나 성공한 읽기다.

import { useCallback, useState } from "react";
import useSWR from "swr";

/** 다시 읽는 간격. */
export const SLOW_INTERVAL_MS = 30_000;
/** 보고 있는 화면에 도는 것이 있을 때의 간격. */
export const FAST_INTERVAL_MS = 5_000;

/**
 * 읽은 결과와 그 때. 때는 읽기가 끝난 시각이라, 캐시에서 되살린 값에도 읽은 때를 붙일 수 있다. `key` 는 그 읽기를 시작한 때의
 * SWR 키를 글로 쓴 것이다(키가 바뀐 뒤 늦게 끝난 읽기를 가르는 데 쓴다).
 */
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
  /**
   * 읽은 값 자리에 이 값을 둔다. 쓰기 요청이 바뀐 값을 응답으로 돌려줄 때, 다음 읽기를 기다리지 않고 그 값을 보이려고 쓴다.
   * 지금 도는 읽기는 이 값을 덮지 못하고(SWR 이 그 읽기의 결과를 버린다), 다음 주기의 읽기가 서버의 값으로 바로잡는다.
   */
  readonly set: (data: T) => void;
}

interface PolledReadOptions<T> {
  /** 읽은 값에 도는 것이 있는가. 참이면 5초마다 읽는다. */
  readonly busy?: (data: T) => boolean;
  /**
   * 참이면 스스로 다시 읽지 않는다. 간격도, 탭이 다시 보일 때도, 연결이 돌아올 때도 읽지 않고 처음 한 번과 `refresh` 를 부를
   * 때만 읽는다(백업 화면은 사람이 "새로 고침" 을 누른 뒤에만 다시 읽는다, 백업 명세 "화면").
   */
  readonly manual?: boolean;
  /** 거짓이면 읽지 않는다. 참으로 바뀌는 때 처음 읽는다(시스템 관리자에게만 읽는 경로를 부를 때 쓴다). 기본은 참이다. */
  readonly enabled?: boolean;
}

async function settle<T>(key: string, read: () => Promise<T>): Promise<Outcome<T>> {
  try {
    const data = await read();
    return { ok: true, key, at: new Date(), data };
  } catch (error: unknown) {
    return { ok: false, key, at: new Date(), error };
  }
}

function without<V>(map: ReadonlyMap<string, V>, key: string): ReadonlyMap<string, V> {
  if (!map.has(key)) {
    return map;
  }
  const next = new Map(map);
  next.delete(key);
  return next;
}

/**
 * 읽기 함수 하나를 주기로 읽는다. 키는 SWR 의 키이고, 같은 키를 두 곳에서 이 훅으로 읽지 않는다. 키가 바뀌면(문서 목록의
 * 거르기가 바뀐 때처럼) 앞 키에서 읽은 값과 실패는 새 키의 것으로 보이지 않는다. 새 키의 첫 읽기가 끝날 때까지 값은 없다.
 */
export function usePolledRead<T>(
  key: readonly unknown[],
  read: (shown: T | undefined) => Promise<T>,
  { busy, manual = false, enabled = true }: PolledReadOptions<T> = {},
): PolledRead<T> {
  const keyText = JSON.stringify(key);
  // 마지막으로 읽은 값은 키마다 둔다. 하나만 두면 A, B, 다시 A로 돌아와 A를 읽다 실패할 때 B의 값에 밀려 A의 값이 사라진다.
  // 키 수는 화면이 거른 조건과 쪽 수만큼이라 한 번 연 화면에서 크게 자라지 않는다.
  const [lastReads, setLasts] = useState<
    ReadonlyMap<string, { readonly data: T; readonly at: Date }>
  >(new Map());
  // 실패도 키마다 둔다. 하나만 두면 A가 실패하는 동안 B를 읽어 성공할 때 A의 실패가 지워져, A로 돌아와 다시 실패하면 시작이 처음
  // 실패한 때가 아니라 돌아온 뒤의 때로 바뀐다. `since` 는 이어진 실패의 시작이고 `at` 은 마지막 실패의 때다.
  const [failures, setFailures] = useState<
    ReadonlyMap<string, { readonly since: Date; readonly at: Date; readonly error: unknown }>
  >(new Map());
  const last = lastReads.get(keyText);
  const known = failures.get(keyText);
  const isBusy = last !== undefined && busy?.(last.data) === true;
  const interval = manual ? 0 : isBusy ? FAST_INTERVAL_MS : SLOW_INTERVAL_MS;
  // SWR 은 `refreshInterval` 이 앞에 그릴 때의 것과 다르면 타이머를 지우고 처음부터 다시 건다(2.5.1 의 소스 `use-swr` 의
  // Polling 을 읽었다). 그릴 때마다 새 함수를 넘기면, 값을 둘 이상 읽는 화면에서 한 값이 읽힐 때마다 다른 값의 타이머가 처음으로
  // 돌아가 그 값은 다시 읽히지 않는다. 그래서 함수를 하나로 두고, 간격이 바뀌거나 이 키의 결과가 새로 담긴 때(함수 안에서 쓰지
  // 않는 의존 둘)에만 바꾼다. 간격은 이 키를 읽었거나 `set` 으로 고쳐 쓴 때부터 세고, 다른 키에 갔다 돌아오면 돌아온 때부터 센다.
  const refreshInterval = useCallback(() => interval, [interval, last?.at, known?.at]);
  const {
    data: cached,
    isValidating,
    mutate,
  } = useSWR(enabled ? key : null, () => settle(keyText, () => read(last?.data)), {
    // 가려진 탭은 읽지 않고, 다시 보이면 포커스 읽기가 바로 한 번 읽는다. SWR 은 포커스 읽기를 5초에 한 번으로 묶는 것이
    // 기본이라, 짧게 가렸다 돌아오면 읽지 않는다. 0 으로 풀어 돌아올 때마다 읽는다(방금 읽은 2초 안은 SWR 이 겹침으로 거른다).
    // 스스로 다시 읽지 않는 읽기(`manual`)는 포커스와 연결 복구의 읽기도 끈다.
    revalidateOnFocus: !manual,
    revalidateOnReconnect: !manual,
    focusThrottleInterval: 0,
    refreshWhenHidden: false,
    refreshInterval,
    onSuccess: (outcome) => {
      if (outcome.ok) {
        setLasts((current) =>
          new Map(current).set(outcome.key, { data: outcome.data, at: outcome.at }),
        );
        setFailures((current) => without(current, outcome.key));
      } else {
        setFailures((current) =>
          new Map(current).set(outcome.key, {
            since: current.get(outcome.key)?.since ?? outcome.at,
            at: outcome.at,
            error: outcome.error,
          }),
        );
      }
    },
  });
  // 화면을 옮기면 훅이 새로 서는데, 방금 읽은 것과 같은 읽기는 SWR 이 합쳐 `onSuccess` 를 다시 부르지 않는다. 읽어 둔 키로 곧바로
  // 돌아올 때도 같다. 그때는 캐시에 있는 그 키의 최신 결과를 상태로 옮겨 담는다. 값을 그냥 캐시에서 읽어 보이기만 하면, 다음 읽기가
  // 실패해 캐시가 실패로 바뀔 때 마지막으로 읽은 값과 실패가 시작된 때를 잃는다. 렌더 도중에 상태를 맞추는 방식이라 담은 뒤 바로
  // 다시 그려지고, 같은 값이면 더 담지 않는다. 다른 키를 보던 사이에 끝난 읽기도 이 길로 들어오므로, 담아 둔 실패보다 캐시의
  // 결과가 늦으면 실패를 갱신하고(시작은 그대로) 성공이면 실패를 지운다.
  if (cached?.key === keyText) {
    if (cached.ok) {
      // 같은 때(밀리초)에 읽은 값과 `set` 이 둔 값이 겹쳐도 나중 값이 이기게, 때가 같으면 값이 다른지로 가른다. 같은 값을 거듭
      // 담지 않으므로 다시 그리기가 끝없이 이어지지 않는다.
      if (
        last === undefined ||
        last.at.getTime() < cached.at.getTime() ||
        (last.at.getTime() === cached.at.getTime() && last.data !== cached.data)
      ) {
        setLasts((current) => new Map(current).set(keyText, { data: cached.data, at: cached.at }));
      }
      // 실패와 성공이 같은 밀리초에 겹쳐도 캐시에 든 성공이 이긴다. 캐시는 그 키의 가장 나중 결과이기 때문이다.
      if (known !== undefined && known.at.getTime() <= cached.at.getTime()) {
        setFailures((current) => without(current, keyText));
      }
    } else if (known === undefined || known.at.getTime() < cached.at.getTime()) {
      setFailures((current) =>
        new Map(current).set(keyText, {
          since: current.get(keyText)?.since ?? cached.at,
          at: cached.at,
          error: cached.error,
        }),
      );
    }
  }
  const failure = known ?? null;
  // 두 함수는 바뀌지 않는다. 쓰기 훅이 이 함수를 의존 목록에 두어도 그릴 때마다 새 요청 함수가 서지 않는다.
  const refresh = useCallback(() => {
    void mutate();
  }, [mutate]);
  const set = useCallback(
    (data: T) => {
      void mutate({ ok: true, key: keyText, at: new Date(), data }, { revalidate: false });
    },
    [mutate, keyText],
  );
  return {
    data: last?.data,
    readAt: last?.at ?? null,
    failure: failure === null ? null : { since: failure.since, error: failure.error },
    isValidating,
    refresh,
    set,
  };
}

/** 시각을 `19:38` 꼴로 쓴다(화면 시간대). */
export function clockOf(at: Date): string {
  const two = (value: number): string => String(value).padStart(2, "0");
  return `${two(at.getHours())}:${two(at.getMinutes())}`;
}
