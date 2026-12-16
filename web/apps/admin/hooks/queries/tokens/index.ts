// 토큰 화면의 훅(admin 명세 "토큰", 티켓 12). 목록은 `usePolledRead` 로 30초마다 읽는다(도는 일이 없어 빠른 주기는 없다).
// 발급과 회수는 한 번에 하나만 가고, 실패는 요청을 보낸 창이 들고 보인다. 발급한 토큰의 원문은 이 훅이 두지 않는다. 요청의
// 결과로 돌려주기만 하고, 값을 창을 닫을 때까지 들고 있는 일은 화면이 메모리에서만 한다.

import { useCallback, useState } from "react";
import { RequestFailure } from "../../../api/failure";
import {
  type KnowledgeBaseOption,
  readKnowledgeBaseOptions,
  readTokens,
  type Token,
} from "../../../api/tokens";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

/** 토큰 목록. 회수한 토큰도 읽고 어느 것을 보일지는 화면이 거른다. */
export function useTokens(): PolledRead<readonly Token[]> {
  return usePolledRead(["tokens"], readTokens);
}

/** 발급 창의 지식베이스 칸이 고를 지식베이스. 창이 열려 있는 동안만 읽는다(창이 이 훅을 쓰는 부품을 그릴 때 선다). */
export function useKnowledgeBaseOptions(): PolledRead<readonly KnowledgeBaseOption[]> {
  return usePolledRead(["knowledge-base-options"], readKnowledgeBaseOptions);
}

/** 쓰기 요청 하나의 상태. */
export interface TokenAction {
  /** 요청이 가는 동안 참이다. 이 동안 다른 동작을 시작할 수 없다. */
  readonly pending: boolean;
  /** 마지막 요청의 실패. 다음 요청을 보내면 걷힌다. */
  readonly failure: RequestFailure | null;
  /** 요청을 보낸다. 성공하면 그 값을, 실패하면 그 실패를 돌려준다(실패는 `failure` 에도 남는다). */
  readonly run: <T>(request: () => Promise<T>) => Promise<{ readonly value: T } | RequestFailure>;
  /** 남은 실패를 걷는다. */
  readonly clear: () => void;
}

/** 쓰기 요청을 하나씩 보내고 그 실패를 든다. 요청 함수는 실패를 모두 `RequestFailure` 로 던진다. */
export function useTokenAction(): TokenAction {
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
  const clear = useCallback(() => {
    setFailure(null);
  }, []);
  return { pending, failure, run, clear };
}
