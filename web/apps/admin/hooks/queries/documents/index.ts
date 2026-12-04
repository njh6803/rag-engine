// 문서 화면의 읽기와 쓰기 훅(admin 명세 "화면"). 목록은 대기나 수집 중인 문서가 보이면 5초마다, 아니면 30초마다 다시 읽는다
// (`usePolledRead`). 지우기와 복구는 요청 하나와 그 결과를 들고, 끝나면 목록을 다시 읽게 한다. 올리기의 순서는 `upload.ts` 다.

import { useCallback, useState } from "react";
import { useSWRConfig } from "swr";
import { RequestFailure } from "../../../api/failure";
import {
  type DocumentList,
  type DocumentQuery,
  type DocumentRow,
  type SourceRow,
  deleteDocument,
  readDocuments,
  readSources,
  restoreDocument,
} from "../../../api/documents";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

export { useUploadQueue, type UploadItem, type UploadQueue, type UploadState } from "./upload";

const DOCUMENTS = "documents";
const SOURCES = "document-sources";

export const documentKeys = {
  list: (query: DocumentQuery) => [DOCUMENTS, query] as const,
  sources: () => [SOURCES] as const,
};

/** 아직 수집이 끝나지 않은 문서가 보이면 참이다. 대기와 수집 중이다. */
export function hasUnfinished(list: DocumentList): boolean {
  return list.documents.some(
    (document) => document.overall_status === "waiting" || document.overall_status === "ingesting",
  );
}

/**
 * 문서 목록 한 쪽. 같은 질의를 두 곳에서 읽지 않는다. 질의가 바뀌면 앞 질의의 값과 실패는 새 질의의 것으로 보이지 않고, 새
 * 질의의 첫 읽기가 끝날 때까지 값이 없다(`usePolledRead`).
 */
export function useDocuments(query: DocumentQuery): PolledRead<DocumentList> {
  return usePolledRead(documentKeys.list(query), () => readDocuments(query), {
    busy: hasUnfinished,
  });
}

/** 지우지 않은 원천. 원천 거르기의 선택지와, 문서의 원천이 밀어 넣는 쪽인지 가져오는 쪽인지 알아보는 데 쓴다. */
export function useSources(): PolledRead<readonly SourceRow[]> {
  return usePolledRead(documentKeys.sources(), readSources);
}

/**
 * 화면이 읽고 있는 문서 목록을 모두 지금 다시 읽고, 다 읽으면 끝난다. 올리기, 지우기, 복구가 끝난 뒤에 부른다. 읽기가 실패해도
 * 던지지 않는다(`usePolledRead` 가 실패를 값으로 돌려준다).
 */
export function useRefreshDocuments(): () => Promise<void> {
  const { mutate } = useSWRConfig();
  return useCallback(async () => {
    await mutate((key) => Array.isArray(key) && key[0] === DOCUMENTS);
  }, [mutate]);
}

export interface DocumentAction {
  /** 요청이 가고 목록을 다시 읽는 동안 참이다. */
  readonly pending: boolean;
  /** 마지막 시도의 실패. 없으면 null 이다. 다음 시도를 보내면 걷힌다. */
  readonly failure: RequestFailure | null;
  /** 요청을 보내고 성공이면 true 를 돌려준다. */
  readonly run: (document: DocumentRow) => Promise<boolean>;
  /** 실패를 걷는다. */
  readonly clear: () => void;
}

function useDocumentAction(
  send: (document: DocumentRow) => Promise<void>,
  onDone: () => Promise<void>,
): DocumentAction {
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const run = useCallback(
    async (document: DocumentRow): Promise<boolean> => {
      setPending(true);
      setFailure(null);
      try {
        await send(document);
        // 목록을 다시 읽을 때까지 진행 중으로 둔다. 그 전에 풀면 아직 옛 목록의 줄에서 같은 동작을 다시 누를 수 있다.
        await onDone();
        return true;
      } catch (error: unknown) {
        // 요청 함수는 실패를 모두 RequestFailure 로 던진다. 그 밖의 예외는 이 코드의 결함이라 덮지 않고 다시 던진다.
        if (!(error instanceof RequestFailure)) {
          throw error;
        }
        setFailure(error);
        return false;
      } finally {
        setPending(false);
      }
    },
    [send, onDone],
  );
  const clear = useCallback(() => {
    setFailure(null);
  }, []);
  return { pending, failure, run, clear };
}

/** 밀어 넣는 원천의 문서를 지운다(수집 API). 끝나면 목록을 다시 읽는다. */
export function useDeleteDocument(): DocumentAction {
  const refresh = useRefreshDocuments();
  return useDocumentAction(
    useCallback((document) => deleteDocument(document.source, document.key), []),
    refresh,
  );
}

/** 임시 삭제한 문서를 복구한다(관리 API). 끝나면 목록을 다시 읽는다. */
export function useRestoreDocument(): DocumentAction {
  const refresh = useRefreshDocuments();
  return useDocumentAction(
    useCallback((document) => restoreDocument(document.id), []),
    refresh,
  );
}
