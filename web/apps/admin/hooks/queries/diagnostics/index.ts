"use client";

// 시스템 화면의 훅(diag-bundle 명세 "화면", 티켓 13). 이 화면은 스스로 다시 읽지 않는다. 처음 한 번 읽고, 사람이 "새로 고침"을
// 누르거나 화면에서 한 일(묶음 삭제)이 끝났을 때만 다시 읽는다(`usePolledRead` 의 `manual`). 컴포넌트는 요청 함수를 직접 부르지
// 않고 이 훅을 쓴다. 이 훅들은 로그인한 화면 안에서만 서고, 시스템 관리자의 화면 부품이 설 때만 읽는다.

import {
  deleteDiagnosticBundle,
  readDiagnosticBundles,
  readReleaseInfo,
  type DiagnosticBundleList,
  type ReleaseInfo,
} from "../../../api/diagnostics";
import { RequestFailure } from "../../../api/failure";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

export const diagnosticKeys = {
  list: () => ["diagnostics", "list"] as const,
  release: () => ["diagnostics", "release"] as const,
};

/** 진단 묶음 목록. 시간대, 남기는 개수, 가장 최근 묶음의 점검 결과가 함께 온다. */
export function useDiagnosticBundles(): PolledRead<DiagnosticBundleList> {
  return usePolledRead(diagnosticKeys.list(), readDiagnosticBundles, { manual: true });
}

/** 릴리스 번호와 계약마다의 버전. */
export function useReleaseInfo(): PolledRead<ReleaseInfo> {
  return usePolledRead(diagnosticKeys.release(), readReleaseInfo, { manual: true });
}

/** 시스템 화면의 쓰기. 동작은 `diagnosticActions` 가 정한다. */
export interface DiagnosticActions {
  readonly remove: (name: string) => Promise<void>;
}

/** 이미 없는 묶음을 지우려 했다는 응답인가. */
function isAlreadyGone(cause: unknown): boolean {
  return (
    cause instanceof RequestFailure &&
    cause.status === 404 &&
    cause.problem !== null &&
    cause.problem.code === "diagnostic_bundle_not_found"
  );
}

/**
 * 쓰기를 만든다. `reload` 는 화면이 읽는 것을 모두 다시 읽는 함수다. 응답이 오면(실패해도) 그 함수를 부르고, 실패는 그대로 던진다.
 * 다만 그 묶음이 이미 없다는 응답(404 `diagnostic_bundle_not_found`)은 성공으로 다룬다. 사람이 지우려던 것이 이미 지워진
 * 상태이므로, 창을 닫고 바뀐 목록을 보이면 된다.
 */
export function diagnosticActions(reload: () => void): DiagnosticActions {
  return {
    remove: async (name) => {
      try {
        await deleteDiagnosticBundle(name);
      } catch (cause) {
        if (!isAlreadyGone(cause)) {
          throw cause;
        }
      } finally {
        reload();
      }
    },
  };
}
