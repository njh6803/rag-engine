"use client";

// 검색 평가 화면의 훅(eval-screen 명세 "화면", 티켓 07). 세트의 목록과 세트 하나, 질의의 목록은 `usePolledRead` 로 30초마다
// 읽는다(도는 일이 없어 빠른 주기는 없다). "더 보기" 로 쪽을 늘리면 그때부터 첫 줄부터 늘린 쪽까지를 함께 다시 읽는다. 쓰기는 한 번에 하나만 가고, 실패는 요청을 보낸 창이 들고 보인다.

import { useCallback, useEffect, useRef, useState } from "react";
import {
  type EvaluationQuery,
  type EvaluationSetDetail,
  type EvaluationSetRow,
  PAGE_SIZE,
  type Pages,
  previewQueryStyle,
  readEvaluationQuery,
  type QueryFilter,
  type QueryStyle,
  readEvaluationQueries,
  readEvaluationSet,
  readEvaluationSets,
  readMaxQueries,
} from "../../../api/evaluations";
import { RequestFailure } from "../../../api/failure";
import { useDebouncedValue } from "../../useDebouncedValue";
import { useOpening } from "../../useOpening";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

/** 질의를 치다 멈춘 뒤 문체를 추정하기까지의 시간. */
export const PREVIEW_DELAY_MS = 400;

/** "50건 더 보기" 로 쪽을 늘려 가며 읽는 목록. 보이는 줄은 `PolledRead` 대로 30초마다 새로 읽는다. */
export type GrowingRead<T> = PolledRead<T> & {
  /** 다음 쪽을 읽는 중이다. */
  readonly loadingMore: boolean;
  /** 다음 쪽을 읽지 못한 까닭. 다시 누르면 걷힌다. 실패가 없으면 null 이다. */
  readonly moreFailure: unknown;
  /** 다음 쪽을 읽어 보이는 줄에 잇는다. 읽는 중이면 아무 일도 하지 않는다. */
  readonly loadMore: () => void;
};

/** 다음 쪽의 읽기 하나. 어느 목록(`scope`, 거르기까지 든다)에서 눌렀는지와 그 결과를 든다. */
interface NextPage {
  readonly scope: string;
  /** 읽지 못한 까닭. 읽는 중이면 null 이다. */
  readonly failure: unknown;
}

/** 보이는 줄이 몇 쪽인가. 아직 줄이 없으면 첫 쪽을 읽는다. */
function pagesOf(shown: Pages<unknown> | undefined, size: number): number {
  return Math.max(1, Math.ceil((shown?.rows.length ?? 0) / size));
}

interface GrowingReadOptions<T> {
  /** 거짓이면 읽지 않는다. 기본은 참이다. */
  readonly enabled?: boolean;
  /** 한 쪽의 줄 수. 기본은 `PAGE_SIZE` 다. */
  readonly pageSize?: number;
  /** 읽은 줄에 도는 것이 있는가. 참이면 5초마다 읽는다. */
  readonly busy?: (data: T) => boolean;
}

/**
 * 첫 줄부터 `pages` 쪽까지를 읽는 함수로 목록을 읽는다. 주기 읽기는 보이는 쪽까지만 읽고, 다음 쪽은 따로 읽어 성공한 때에만
 * 보이는 값으로 둔다. 다음 쪽만 실패하는 동안에도 보이는 줄은 새로 읽히고, 보이는 줄의 실패는 `failure` 에 그대로 남는다.
 */
export function useGrowingRead<T extends Pages<unknown>>(
  key: readonly unknown[],
  readPages: (pages: number) => Promise<T>,
  { enabled = true, pageSize = PAGE_SIZE, busy }: GrowingReadOptions<T> = {},
): GrowingRead<T> {
  const scope = JSON.stringify(key);
  const read = usePolledRead<T>(key, (shown) => readPages(pagesOf(shown, pageSize)), {
    enabled,
    ...(busy === undefined ? {} : { busy }),
  });
  const { data, set, refresh: readAgain } = read;
  const [next, setNext] = useState<NextPage | null>(null);
  // 지금 보는 목록. 화면을 떠나면 null 이다.
  const showing = useRef<string | null>(null);
  useEffect(() => {
    showing.current = scope;
    return () => {
      showing.current = null;
    };
  }, [scope]);
  const refreshes = useRef(0);
  const refresh = useCallback(() => {
    refreshes.current += 1;
    readAgain();
  }, [readAgain]);
  const mine = next?.scope === scope ? next : null;
  const loadingMore = mine !== null && mine.failure === null;

  /** 읽는 사이에 `refresh` 를 부른 일(질의의 추가, 수정, 삭제나 세트의 삭제)이 있으면 읽은 값에 그 일이 빠졌을 수 있어 다시 읽는다. */
  async function readUndisturbed(pages: number): Promise<T> {
    let before: number;
    let found: T;
    do {
      before = refreshes.current;
      found = await readPages(pages);
    } while (refreshes.current !== before);
    return found;
  }

  function loadMore(): void {
    if (data === undefined || loadingMore) {
      return;
    }
    const asked: NextPage = { scope, failure: null };
    const finish = (result: NextPage | null): void => {
      setNext((current) => (current === asked ? result : current));
    };
    setNext(asked);
    readUndisturbed(Math.floor(data.rows.length / pageSize) + 1).then(
      (found) => {
        finish(null);
        // `set` 은 지금 보는 목록에 값을 둔다. 읽는 사이에 거르기를 바꿨으면 다른 목록의 줄이라 버린다. 화면을 떠났으면 돌아온
        // 화면이 캐시에 새로 읽어 둔 줄을 옛 줄로 덮으므로 버린다.
        if (showing.current === scope) {
          set(found);
        }
      },
      (error: unknown) => {
        finish({ scope, failure: error });
      },
    );
  }

  return { ...read, refresh, loadingMore, moreFailure: mine?.failure ?? null, loadMore };
}

/** 평가 세트의 목록. */
export function useEvaluationSets(): GrowingRead<
  Pages<EvaluationSetRow> & { readonly total: number }
> {
  return useGrowingRead(["evaluation-sets"], readEvaluationSets);
}

/** 평가 세트 하나. 없는 UUID 이면 읽기가 404 `evaluation_set_not_found` 로 실패한다. */
export function useEvaluationSet(id: string): PolledRead<EvaluationSetDetail> {
  return usePolledRead(["evaluation-set", id], () => readEvaluationSet(id));
}

/**
 * 주소가 가리키는 질의 하나. `queryId` 가 null 이면 읽지 않는다. 창이 열려 있는 동안 바뀌지 않게 다시 읽지 않고, 키에 화면을 연
 * 때를 넣어 앞서 읽어 둔 옛 값으로 창을 채우지 않는다(창의 칸은 처음 받은 값으로 굳는다).
 */
export function useLinkedQuery(setId: string, queryId: string | null): PolledRead<EvaluationQuery> {
  const opening = useOpening();
  return usePolledRead(
    ["evaluation-linked-query", setId, queryId, opening],
    () => readEvaluationQuery(setId, queryId ?? ""),
    { enabled: queryId !== null, manual: true },
  );
}

/** 거른 질의의 목록. */
export function useEvaluationQueries(
  setId: string,
  filter: QueryFilter,
): GrowingRead<Pages<EvaluationQuery>> {
  return useGrowingRead(["evaluation-queries", setId, filter], (pages) =>
    readEvaluationQueries(setId, filter, pages),
  );
}

/** 평가 세트 하나의 질의 수 상한. 올리는 창을 열 때 한 번 읽고, 읽기 전이나 읽지 못하면 null 이다. */
export function useMaxQueries(): number | null {
  return usePolledRead(["evaluation-options"], readMaxQueries, { manual: true }).data ?? null;
}

/**
 * 저장 전에 보일 문체의 추정. `enabled` 가 거짓이거나(사람이 문체를 골랐다) 질의가 비면 부르지 않는다. 질의를 고치면 새 추정이
 * 올 때까지 앞의 추정을 보인다. 추정하지 못하면 앞의 추정을 지운다(저장할 때 서버가 다시 추정한다).
 */
export function useStylePreview(query: string, enabled: boolean): QueryStyle | null {
  const settled = useDebouncedValue(query.trim(), PREVIEW_DELAY_MS);
  const [preview, setPreview] = useState<QueryStyle | null>(null);
  useEffect(() => {
    if (!enabled || settled === "") {
      return undefined;
    }
    let live = true;
    void previewQueryStyle(settled)
      .then((style) => {
        if (live) {
          setPreview(style);
        }
      })
      .catch((error: unknown) => {
        if (!(error instanceof RequestFailure)) {
          throw error;
        }
        if (live) {
          setPreview(null);
        }
      });
    return () => {
      live = false;
    };
  }, [settled, enabled]);
  return query.trim() === "" ? null : preview;
}

/** 쓰기 요청 하나의 상태. */
export interface EvaluationAction {
  /** 요청이 가는 동안 참이다. 이 동안 다른 동작을 시작할 수 없다. */
  readonly pending: boolean;
  /** 마지막 요청의 실패. 다음 요청을 보내면 걷힌다. */
  readonly failure: RequestFailure | null;
  /** 마지막 요청의 실패를 걷는다. */
  readonly reset: () => void;
  /** 요청을 보낸다. 성공하면 그 값을, 실패하면 그 실패를 돌려준다(실패는 `failure` 에도 남는다). */
  readonly run: <T>(request: () => Promise<T>) => Promise<{ readonly value: T } | RequestFailure>;
}

/** 쓰기 요청을 하나씩 보내고 그 실패를 든다. 요청 함수는 실패를 모두 `RequestFailure` 로 던진다. */
export function useEvaluationAction(): EvaluationAction {
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const run = useCallback(async <T>(request: () => Promise<T>) => {
    setPending(true);
    setFailure(null);
    try {
      return { value: await request() };
    } catch (error: unknown) {
      if (!(error instanceof RequestFailure)) {
        throw error;
      }
      setFailure(error);
      return error;
    } finally {
      setPending(false);
    }
  }, []);
  const reset = useCallback(() => {
    setFailure(null);
  }, []);
  return { pending, failure, reset, run };
}
