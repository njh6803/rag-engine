// 그룹 화면의 훅(group-kb 명세 "화면", 티켓 05). 목록과 그룹 하나는 `usePolledRead` 로 30초마다 읽는다(도는 일이 없어 빠른 주기는
// 없다). 쓰기(생성, 수정, 삭제)는 한 번에 하나만 가고, 실패는 요청을 보낸 창이 들고 보인다. 창이 성공으로 닫히면 쓰는 쪽이 아래
// 화면을 서버에서 다시 읽는다.

import { useCallback, useState } from "react";
import { RequestFailure } from "../../../api/failure";
import { type Group, type GroupDetail, readGroup, readGroups } from "../../../api/groups";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

/** 그룹 목록. 원천 만들기 창의 그룹 칸, 파일 올리기 창의 그룹 칸, 문서 목록의 그룹 거르기도 같은 읽기를 쓴다. */
export function useGroups(): PolledRead<readonly Group[]> {
  return usePolledRead(["groups"], readGroups);
}

/** 그룹 하나. 없는 UUID 이면 읽기가 404 `group_not_found` 로 실패한다. */
export function useGroup(id: string): PolledRead<GroupDetail> {
  return usePolledRead(["group", id], () => readGroup(id));
}

/** 쓰기 요청 하나의 상태. */
export interface GroupAction {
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
export function useGroupAction(): GroupAction {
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
