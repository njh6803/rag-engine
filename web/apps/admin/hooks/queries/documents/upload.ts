// 파일 올리기의 순서와 상태(admin 명세 "화면", "큰 파일 올리기와 중계의 30초 한도"). 파일마다 수집 API 요청 하나이고, 한 번에 하나씩
// 차례로 보낸다. 형식(PDF, DOCX, HWPX)과 크기는 보내기 전에 화면이 보고(상한은 "지금 누구인지"의 `max_upload_mb`), 서버의
// 거절(413, 415)도 그 파일의 자리에 적는다. 올리는 도중 창을 닫으면(`abort`) 보내던 요청을 끊고 남은 파일은 보내지 않는다.
//
// 브라우저의 fetch 에는 올린 바이트를 알리는 이벤트가 없어서 진행 막대는 값을 모르는 상태(도는 표시)로 보인다.

import { useCallback, useEffect, useRef, useState } from "react";
import { describeFailure, RequestFailure } from "../../../api/failure";
import { extensionOf, SUPPORTED_EXTENSIONS, uploadDocument } from "../../../api/documents";

export type UploadState =
  /** 앞 파일이 끝나기를 기다린다. */
  | { readonly kind: "waiting" }
  | { readonly kind: "uploading" }
  /** 서버가 받았다. 차례가 오면 수집한다. */
  | { readonly kind: "received" }
  /** 받지 않았다. 보내기 전에 화면이 거절했거나 서버가 거절했다. */
  | { readonly kind: "rejected"; readonly reason: string }
  /**
   * 창을 닫아 끊었다. 올리던 파일과 차례가 오지 않은 파일이 이 상태다. 올리던 파일은 서버가 연결이 끊기기 전에 받아 저장했는지
   * 알 수 없어서(`mayHaveArrived`) 올리지 못했다고 단정하지 않는다. 차례가 오지 않은 파일은 보낸 적이 없다.
   */
  | { readonly kind: "interrupted"; readonly mayHaveArrived: boolean };

export interface UploadItem {
  readonly id: number;
  readonly name: string;
  /** 바이트. */
  readonly size: number;
  readonly state: UploadState;
}

const BYTES_PER_MIB = 1024 * 1024;

const TYPE_REASON = "이 형식은 받지 않습니다. PDF, DOCX, HWPX만 받습니다.";
const UNEXPECTED_REASON =
  "예상하지 못한 오류로 올리지 못했습니다. 화면을 새로 연 뒤 다시 올리세요.";

function sizeReason(maxUploadMb: number): string {
  return `${String(maxUploadMb)}MB를 넘어 올릴 수 없습니다. 파일을 나눠 올리세요.`;
}

/** 보내기 전에 화면이 거절하는 까닭. 받을 수 있으면 null 이다. 형식을 먼저 보고 크기를 본다. */
export function rejectionBefore(
  file: { readonly name: string; readonly size: number },
  maxUploadMb: number,
): string | null {
  if (!SUPPORTED_EXTENSIONS.some((extension) => extension === extensionOf(file.name))) {
    return TYPE_REASON;
  }
  return file.size > maxUploadMb * BYTES_PER_MIB ? sizeReason(maxUploadMb) : null;
}

/** 서버가 거절한 까닭. 413 과 415 는 프록시가 낸 글자뿐인 응답이어도 같은 말로 적는다. */
function reasonOfFailure(error: RequestFailure, maxUploadMb: number): string {
  if (error.status === 413) {
    return sizeReason(maxUploadMb);
  }
  if (error.status === 415) {
    return TYPE_REASON;
  }
  return describeFailure(error).message;
}

interface UploadQueueOptions {
  /** 올릴 수 있는 파일의 크기 상한(MB). "지금 누구인지"가 알려 준 값이다. */
  readonly maxUploadMb: number;
  /** 문서가 들어갈 그룹의 UUID. null 이면 그룹을 싣지 않아 서버가 기본 그룹에 넣는다. */
  readonly group: string | null;
  /** 서버가 파일 하나를 받을 때마다 부른다. 문서 목록을 다시 읽는 데 쓴다. */
  readonly onReceived: () => void;
}

export interface UploadQueue {
  readonly items: readonly UploadItem[];
  /** 올리는 중이거나 차례를 기다리는 파일이 있다. */
  readonly active: boolean;
  /** 파일을 받아 새 묶음으로 올린다. 올리는 중이면 받지 않는다. */
  readonly add: (files: readonly File[]) => void;
  /** 보내던 요청을 끊고 남은 파일은 보내지 않는다. */
  readonly abort: () => void;
}

export function useUploadQueue({
  maxUploadMb,
  group,
  onReceived,
}: UploadQueueOptions): UploadQueue {
  const [items, setItems] = useState<readonly UploadItem[]>([]);
  const controller = useRef<AbortController | null>(null);
  const counter = useRef(0);
  const received = useRef(onReceived);
  received.current = onReceived;

  const patch = useCallback((ids: readonly number[], state: UploadState): void => {
    setItems((current) =>
      current.map((item) => (ids.includes(item.id) ? { ...item, state } : item)),
    );
  }, []);

  const run = useCallback(
    async (queue: readonly { readonly id: number; readonly file: File }[], signal: AbortSignal) => {
      for (const [index, { id, file }] of queue.entries()) {
        patch([id], { kind: "uploading" });
        try {
          await uploadDocument(file, signal, group);
          patch([id], { kind: "received" });
          received.current();
        } catch (error: unknown) {
          if (signal.aborted) {
            patch([id], { kind: "interrupted", mayHaveArrived: true });
            patch(
              queue.slice(index + 1).map((left) => left.id),
              { kind: "interrupted", mayHaveArrived: false },
            );
            return;
          }
          // 요청 함수는 서버의 실패를 모두 RequestFailure 로 던진다. 그 밖의 예외는 이 코드의 결함이라 덮지 않고 다시 던진다. 다만
          // 던지기 전에 올리던 파일과 남은 파일을 거절로 적어, 항목이 올리는 중에 남아 파일 고르기가 영영 꺼지지 않게 한다.
          if (!(error instanceof RequestFailure)) {
            patch(
              queue.slice(index).map((left) => left.id),
              { kind: "rejected", reason: UNEXPECTED_REASON },
            );
            throw error;
          }
          patch([id], { kind: "rejected", reason: reasonOfFailure(error, maxUploadMb) });
        }
      }
    },
    [patch, maxUploadMb, group],
  );

  const add = useCallback(
    (files: readonly File[]): void => {
      if (controller.current !== null || files.length === 0) {
        return;
      }
      const batch = files.map((file) => {
        counter.current += 1;
        return { id: counter.current, file, reason: rejectionBefore(file, maxUploadMb) };
      });
      setItems(
        batch.map(({ id, file, reason }) => ({
          id,
          name: file.name,
          size: file.size,
          state: reason === null ? { kind: "waiting" } : { kind: "rejected", reason },
        })),
      );
      const queue = batch.filter(({ reason }) => reason === null);
      if (queue.length === 0) {
        return;
      }
      const own = new AbortController();
      controller.current = own;
      void run(queue, own.signal).finally(() => {
        controller.current = null;
      });
    },
    [run, maxUploadMb],
  );

  const abort = useCallback((): void => {
    controller.current?.abort();
  }, []);

  // 화면을 떠나도 올리기가 이어지지 않게 한다.
  useEffect(
    () => () => {
      controller.current?.abort();
    },
    [],
  );

  const active = items.some(
    (item) => item.state.kind === "waiting" || item.state.kind === "uploading",
  );
  return { items, active, add, abort };
}
