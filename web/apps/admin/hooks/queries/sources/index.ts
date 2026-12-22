// 원천 화면의 훅(admin 명세 "화면", 티켓 19). 읽기는 `usePolledRead` 로 주기를 두고, 도는 것이 있으면 5초마다 읽는다. 도는 것은
// 도는 동기화(대기 중이거나 돌고 있는 기록)와 지우거나 복구하거나 옮기는 작업(`change`)이다. 쓰기(동기화, 취소, 일시 중지, 지우기, 복구)는
// 한 번에 하나만 가고, 끝나면 읽기를 바로 다시 해 화면이 서버의 값을 따라가게 한다.

import { useCallback, useState } from "react";
import { RequestFailure } from "../../../api/failure";
import {
  cancelSync,
  deleteSource,
  pauseSource,
  readSource,
  readSources,
  readSyncRecords,
  restoreSource,
  resumeSource,
  startSync,
  type Source,
  type SyncOptions,
  type SyncRecord,
} from "../../../api/sources";
import { isActive } from "../../../format/sources";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

export const sourceKeys = {
  list: () => ["sources"] as const,
  one: (name: string) => ["source", name] as const,
  records: (name: string) => ["sync-records", name] as const,
};

/** 원천에 도는 것이 있는가. 도는 동기화나 지우거나 복구하거나 옮기는 작업이다. */
export function isBusy(source: Source): boolean {
  return source.change !== null || isActive(source.last_sync);
}

/** 원천 목록. 지운 원천도 읽고 어느 것을 보일지는 화면이 거른다. */
export function useSources(): PolledRead<readonly Source[]> {
  return usePolledRead(sourceKeys.list(), readSources, {
    busy: (sources) => sources.some(isBusy),
  });
}

/** 원천 하나. */
export function useSource(name: string): PolledRead<Source> {
  return usePolledRead(sourceKeys.one(name), () => readSource(name), { busy: isBusy });
}

/** 그 원천의 동기화 기록. 대기 중이거나 도는 기록이 있으면 5초마다 읽는다. */
export function useSyncRecords(name: string): PolledRead<readonly SyncRecord[]> {
  return usePolledRead(sourceKeys.records(name), () => readSyncRecords(name), {
    busy: (records) => records.some(isActive),
  });
}

/** 쓰기 요청 하나의 상태. */
export interface SourceAction {
  /** 요청이 가는 동안 참이다. 이 동안 다른 동작을 시작할 수 없다. */
  readonly pending: boolean;
  /** 마지막 요청의 실패. 다음 요청을 보내면 걷힌다. */
  readonly failure: RequestFailure | null;
  /** 요청을 보낸다. 성공하면 null 이고 실패하면 그 실패다(`failure` 에도 남는다). */
  readonly run: (request: () => Promise<void>) => Promise<RequestFailure | null>;
  /** 남은 실패를 걷는다. */
  readonly clear: () => void;
}

/** 쓰기 요청을 하나씩 보내고 그 실패를 든다. 요청 함수는 실패를 모두 `RequestFailure` 로 던진다. */
export function useSourceAction(): SourceAction {
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const run = useCallback(async (request: () => Promise<void>) => {
    setPending(true);
    setFailure(null);
    try {
      await request();
      return null;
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

/** 화면이 보내는 쓰기 요청들. 이름을 한 번 묶어 둔다. */
export function sourceRequests(name: string) {
  return {
    sync: (options: SyncOptions) => startSync(name, options),
    cancel: (recordId: string) => cancelSync(name, recordId),
    pause: () => pauseSource(name),
    resume: () => resumeSource(name),
    remove: () => deleteSource(name),
    restore: () => restoreSource(name),
  };
}
