"use client";

// 시스템 화면(`/system`, diag-bundle 명세 "화면"). 시스템 관리자만 연다. 관리자가 주소로 열면 서버에 묻지 않고 "이 계정으로는 볼 수
// 없습니다" 안내만 보인다. 이 화면은 스스로 다시 읽지 않는다. 처음 한 번 읽고, "새로 고침"을 누르거나 묶음 삭제가 끝났을 때만
// 목록과 릴리스 정보를 함께 다시 읽는다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다. 목록이 묶음 폴더가 없다고 답한 것
// (503)은 읽기 실패가 아니라 이 설치의 상태라서 묶음 절 안의 경고로 보이고, 위의 알림은 띄우지 않는다.

import { isFolderUnavailable } from "../../api/diagnostics";
import {
  diagnosticActions,
  useDiagnosticBundles,
  useReleaseInfo,
} from "../../hooks/queries/diagnostics";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { SystemDenied } from "../organisms/SystemDenied";
import { SystemView } from "../organisms/SystemView";
import { AdminScreen } from "./AdminScreen";

/** 시스템 관리자의 화면. 시스템 경로는 이 단계만 부를 수 있어서 이 부품이 설 때만 읽는다. */
function ConnectedSystem() {
  const bundles = useDiagnosticBundles();
  const release = useReleaseInfo();

  function reload(): void {
    bundles.refresh();
    release.refresh();
  }

  const folderMissing = bundles.failure !== null && isFolderUnavailable(bundles.failure.error);
  // 읽기가 실패하면 그 가운데 가장 먼저 시작된 실패를 보인다. 마지막으로 읽은 값은 그대로 둔다.
  const failures = [...(folderMissing ? [] : [bundles]), release].flatMap((read) =>
    read.failure === null ? [] : [{ failure: read.failure, readAt: read.readAt }],
  );
  const failed = failures.toSorted(
    (a, b) => a.failure.since.getTime() - b.failure.since.getTime(),
  )[0];

  return (
    <SystemView
      list={bundles.data ?? null}
      folderMissing={folderMissing}
      reading={bundles.failure === null}
      release={release.data ?? null}
      releaseReading={release.failure === null}
      notice={
        failed === undefined ? null : (
          <ReadFailureAlert
            since={failed.failure.since}
            readAt={failed.readAt}
            error={failed.failure.error}
          />
        )
      }
      actions={diagnosticActions(reload)}
      onRefresh={reload}
    />
  );
}

export function SystemPage() {
  return (
    <AdminScreen current="system">
      {(me) => (me.tier === "system_admin" ? <ConnectedSystem /> : <SystemDenied />)}
    </AdminScreen>
  );
}
