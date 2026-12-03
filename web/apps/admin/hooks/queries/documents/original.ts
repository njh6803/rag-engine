// 원본 탭이 서버에 한 번 물어보는 훅(admin 명세 "원본 내기", 티켓 18). 원본은 파일 하나를 통째로 읽어 해시를 대 보는 요청이라
// 주기로 다시 읽지 않는다. 탭을 열 때(이 훅을 쓰는 부품이 설 때) 한 번 부르고, 탭을 닫았다 다시 열면 다시 부른다. 그래서 "폴더가
// 다시 붙으면 이 탭을 다시 누르세요"가 맞는 안내다.

import { useEffect, useState } from "react";
import { probeOriginal } from "../../../api/documents/original";

export type OriginalProbe =
  | { readonly state: "checking" }
  | { readonly state: "ready" }
  | { readonly state: "failed"; readonly error: unknown };

const CHECKING: OriginalProbe = { state: "checking" };

/** 문서의 원본을 한 번 불러 보고 그 결과를 돌려준다. 문서가 바뀌거나 부품이 사라지면 요청을 끊는다. */
export function useOriginalProbe(documentId: string): OriginalProbe {
  const [result, setResult] = useState<{ readonly id: string; readonly probe: OriginalProbe }>({
    id: documentId,
    probe: CHECKING,
  });

  useEffect(() => {
    const controller = new AbortController();
    probeOriginal(documentId, controller.signal).then(
      () => {
        setResult({ id: documentId, probe: { state: "ready" } });
      },
      (error: unknown) => {
        if (!controller.signal.aborted) {
          setResult({ id: documentId, probe: { state: "failed", error } });
        }
      },
    );
    return () => {
      controller.abort();
    };
  }, [documentId]);

  // 문서가 바뀐 직후의 한 번은 앞 문서의 결과가 아니라 확인 중으로 본다.
  return result.id === documentId ? result.probe : CHECKING;
}
