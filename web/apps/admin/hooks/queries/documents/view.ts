// 문서 하나의 화면이 읽는 훅(admin 명세 "화면", 티켓 16). 문서는 대기나 수집 중이면 5초마다, 아니면 30초마다 다시 읽는다. 조각과
// 파싱 결과는 문서가 아직 끝나지 않았으면 5초마다 읽어, 수집이 끝나는 대로 화면에 선다. 같은 키를 두 곳에서 읽지 않는다
// (`usePolledRead`).

import { useCallback, useRef, useState } from "react";
import {
  type ChunkList,
  type ChunkQuery,
  type ContentPage,
  readChunks,
  readContent,
  readDocument,
} from "../../../api/documents/view";
import { type DocumentRow, reingestDocument } from "../../../api/documents";
import { RequestFailure } from "../../../api/failure";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

const DOCUMENT = "document";
const CHUNKS = "document-chunks";
const CONTENT = "document-content";

export const documentViewKeys = {
  document: (documentId: string) => [DOCUMENT, documentId] as const,
  chunks: (query: ChunkQuery) => [CHUNKS, query] as const,
  content: (documentId: string, start: number) => [CONTENT, documentId, start] as const,
};

/** 수집이 끝나지 않은 문서다. 대기와 수집 중이다. */
export function isUnfinished(document: DocumentRow): boolean {
  return document.overall_status === "waiting" || document.overall_status === "ingesting";
}

/** 문서 하나. 없는 문서(404)는 읽기 실패로 돌려준다. */
export function useDocument(documentId: string): PolledRead<DocumentRow> {
  return usePolledRead(documentViewKeys.document(documentId), () => readDocument(documentId), {
    busy: isUnfinished,
  });
}

export interface ReingestAction {
  /** 요청이 가는 동안 참이다. */
  readonly pending: boolean;
  /** 마지막 시도의 실패. 없으면 null 이다. 다음 시도를 보내거나 문서의 상태가 달라지면 걷힌다. */
  readonly failure: RequestFailure | null;
  /** 요청을 보내고 성공이면 true 를 돌려준다. 요청이 가는 동안 다시 부르면 보내지 않고 false 를 돌려준다. */
  readonly run: () => Promise<boolean>;
}

/** 거절된 시도와 그 시도를 보낼 때 화면에 있던 문서의 상태. 상태가 달라지면 그 실패는 낡았다. */
interface RecordedFailure {
  readonly error: RequestFailure;
  readonly status: DocumentRow["overall_status"] | undefined;
}

/**
 * 이 문서를 다시 수집한다. 성공하면 서버가 답한 문서(곧바로 대기로 바뀐 것)를 읽은 값 자리에 두어, 다음 읽기를 기다리지 않고
 * 상태가 바뀐 것을 보인다. 실패하면(그 사이 다른 운영자가 눌렀거나 수집이 끝났을 수 있다) 문서를 다시 읽어 지금의 상태를 보인다.
 * 실패는 보낼 때의 문서 상태에 딸려 있어서, 그 사이 상태가 달라졌으면(이미 성공했거나 다른 운영자가 다시 수집 중이다) 걷는다.
 * 걷지 않으면 문서가 나중에 다시 실패해 단추가 돌아왔을 때 옛 알림이 함께 되살아난다.
 */
export function useReingestDocument(
  documentId: string,
  document: PolledRead<DocumentRow>,
): ReingestAction {
  const [pending, setPending] = useState(false);
  const [recorded, setRecorded] = useState<RecordedFailure | null>(null);
  // 단추를 두 번 눌러 이벤트가 겹쳐도 요청은 하나만 간다. 상태(`pending`)는 다음 그림부터 보여 그 사이의 겹침을 막지 못한다.
  const running = useRef(false);
  const { set, refresh } = document;
  const status = document.data?.overall_status;
  const failure = recorded !== null && recorded.status === status ? recorded.error : null;
  if (recorded !== null && failure === null) {
    // 그림을 그리는 도중에 낡은 기록을 비운다(React 가 이 그림을 버리고 바로 다시 그린다). 효과로 비우면 낡은 알림이 한 번 비친다.
    setRecorded(null);
  }
  const run = useCallback(async (): Promise<boolean> => {
    if (running.current) {
      return false;
    }
    running.current = true;
    setPending(true);
    setRecorded(null);
    try {
      set(await reingestDocument(documentId));
      return true;
    } catch (error: unknown) {
      // 요청 함수는 실패를 모두 RequestFailure 로 던진다. 그 밖의 예외는 이 코드의 결함이라 덮지 않고 다시 던진다.
      if (!(error instanceof RequestFailure)) {
        throw error;
      }
      setRecorded({ error, status });
      refresh();
      return false;
    } finally {
      running.current = false;
      setPending(false);
    }
  }, [documentId, set, refresh, status]);
  return { pending, failure, run };
}

/** 조각 목록 한 쪽. `unfinished` 가 참이면 5초마다 읽는다(문서의 수집이 끝나면 조각이 생긴다). */
export function useChunks(query: ChunkQuery, unfinished: boolean): PolledRead<ChunkList> {
  return usePolledRead(documentViewKeys.chunks(query), () => readChunks(query), {
    busy: () => unfinished,
  });
}

/** 파싱 결과의 블록 한 토막. `unfinished` 가 참이면 5초마다 읽는다. */
export function useContent(
  documentId: string,
  start: number,
  unfinished: boolean,
): PolledRead<ContentPage> {
  return usePolledRead(
    documentViewKeys.content(documentId, start),
    () => readContent(documentId, start),
    { busy: () => unfinished },
  );
}
