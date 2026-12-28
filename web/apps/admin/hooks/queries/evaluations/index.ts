"use client";

// 검색 평가 화면의 훅(eval-screen 명세 "화면", 티켓 07). 세트의 목록과 세트 하나, 질의의 목록은 `usePolledRead` 로 30초마다
// 읽는다(도는 일이 없어 빠른 주기는 없다). "더 보기" 로 쪽을 늘리면 첫 줄부터 그 쪽까지를 함께 다시 읽고, 읽는 동안에는 앞에
// 읽은 줄을 그대로 보인다. 쓰기는 한 번에 하나만 가고, 실패는 요청을 보낸 창이 들고 보인다.

import { useCallback, useEffect, useState } from "react";
import {
  type EvaluationQuery,
  type EvaluationSetDetail,
  type EvaluationSetRow,
  type Pages,
  previewQueryStyle,
  type QueryFilter,
  type QueryStyle,
  readEvaluationQueries,
  readEvaluationSet,
  readEvaluationSets,
} from "../../../api/evaluations";
import { RequestFailure } from "../../../api/failure";
import { useDebouncedValue } from "../../useDebouncedValue";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

/** 질의를 치다 멈춘 뒤 문체를 추정하기까지의 시간. */
export const PREVIEW_DELAY_MS = 400;

/** 읽기와, 쪽을 늘려 다음 쪽까지 읽는 중인지. */
export type KeptRead<T> = PolledRead<T> & { readonly loadingMore: boolean };

/**
 * 쪽을 늘리면 새 키의 첫 읽기가 끝나기 전까지 값이 없다. 그동안 같은 범위(`scope`)의 앞 값을 보인다. 범위가 바뀌면(거르기가
 * 바뀐 때) 앞 값을 보이지 않는다.
 */
function useKept<T>(scope: string, read: PolledRead<T>): KeptRead<T> {
  const [kept, setKept] = useState<{ readonly scope: string; readonly data: T } | null>(null);
  const { data } = read;
  if (data !== undefined && (kept === null || kept.scope !== scope || kept.data !== data)) {
    setKept({ scope, data });
  }
  const shown = data ?? (kept?.scope === scope ? kept.data : undefined);
  return {
    ...read,
    data: shown,
    loadingMore: data === undefined && shown !== undefined && read.failure === null,
  };
}

/** 평가 세트의 목록. `pages` 쪽까지 읽는다. */
export function useEvaluationSets(
  pages: number,
): KeptRead<Pages<EvaluationSetRow> & { readonly total: number }> {
  return useKept(
    "evaluation-sets",
    usePolledRead(["evaluation-sets", pages], () => readEvaluationSets(pages)),
  );
}

/** 평가 세트 하나. 없는 UUID 이면 읽기가 404 `evaluation_set_not_found` 로 실패한다. */
export function useEvaluationSet(id: string): PolledRead<EvaluationSetDetail> {
  return usePolledRead(["evaluation-set", id], () => readEvaluationSet(id));
}

/** 거른 질의의 목록. `pages` 쪽까지 읽는다. */
export function useEvaluationQueries(
  setId: string,
  filter: QueryFilter,
  pages: number,
): KeptRead<Pages<EvaluationQuery>> {
  return useKept(
    JSON.stringify([setId, filter]),
    usePolledRead(["evaluation-queries", setId, filter, pages], () =>
      readEvaluationQueries(setId, filter, pages),
    ),
  );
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
  return { pending, failure, run };
}
