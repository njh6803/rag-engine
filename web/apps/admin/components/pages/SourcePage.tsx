"use client";

// 원천 하나의 화면(`/sources/<이름>`과 `/sources/<이름>/settings`, admin 명세 "화면", 그려 둔 보드 src-detail 과 그 갈래).
// 원천과 그 동기화 기록을 읽어 설정 요약, 도는 동기화의 진행, 기록 표를 보이고 지금 동기화, 동기화 취소, 일시 중지와 다시 시작,
// 지우기와 복구를 일으킨다. 설정 탭(`view="settings"`)은 그룹, 폴더, 제외 패턴, 일정을 고치는 양식을 기록 표 자리에 세운다.
// 도는 동기화나 지우거나 복구하거나 옮기는 작업이 있으면 5초마다 다시 읽는다.
//
// 확인 창(지금 동기화, 취소, 지우기)의 요청은 창 안에서 실패를 알리고 창을 그대로 둔다. 머리의 동작(일시 중지, 다시 시작, 복구)의
// 실패는 화면 위에 알린다. 취소를 눌렀을 때 그 동기화가 이미 끝났으면(409 `sync_not_running`) 창을 닫고 다시 읽은 결과를 보이며
// 사람의 말로 알린다.

import { Alert, Progress } from "@rag-engine/ui";
import { useState } from "react";
import { describeFailure } from "../../api/failure";
import type { SyncOptions } from "../../api/sources";
import { activeOf, folderOf } from "../../format/sources";
import { monthDayTime } from "../../format/time";
import {
  sourceRequests,
  useSource,
  useSourceAction,
  useSyncRecords,
} from "../../hooks/queries/sources";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { CancelSyncDialog, DeleteSourceDialog, SyncDialog } from "../organisms/SourceDialogs";
import { SourceDetail, type SourceTab } from "../organisms/SourceDetail";
import { AdminScreen } from "./AdminScreen";
import { SourceSettings } from "./SourceSettings";

type DialogKind = "sync" | "cancel" | "delete";

function Content({ name, view }: { readonly name: string; readonly view: SourceTab }) {
  const source = useSource(name);
  const records = useSyncRecords(name);
  const requests = sourceRequests(name);
  const header = useSourceAction();
  const dialogAction = useSourceAction();
  const [dialog, setDialog] = useState<DialogKind | null>(null);
  const [ended, setEnded] = useState(false);
  // 취소 창을 열 때 사람이 본 동기화. 창을 열어 둔 사이 새 동기화가 시작돼도 보던 것만 취소한다(이미 끝났으면 409).
  const [cancelTarget, setCancelTarget] = useState<string | null>(null);

  const refresh = (): void => {
    source.refresh();
    records.refresh();
  };
  const open = (kind: DialogKind): void => {
    dialogAction.clear();
    header.clear();
    setEnded(false);
    setDialog(kind);
  };
  const close = (): void => {
    dialogAction.clear();
    setDialog(null);
  };
  /** 확인 창의 요청을 보낸다. 성공하면 창을 닫고, 실패하면 창에 둔 채 서버의 값을 다시 읽는다. */
  const confirm = (request: () => Promise<void>): void => {
    void dialogAction.run(request).then((failure) => {
      if (failure === null) {
        setDialog(null);
      }
      refresh();
    });
  };
  const doHeader = (request: () => Promise<void>): void => {
    setEnded(false);
    void header.run(request).then(refresh);
  };

  const data = source.data;
  const running = data === undefined ? null : activeOf(data.last_sync);
  const headerFailure = header.failure === null ? null : describeFailure(header.failure);
  // 원천과 기록은 따로 읽는다. 어느 쪽이 실패해도 알리고, 원천 쪽을 먼저 알린다.
  const readFailure =
    source.failure !== null
      ? { failure: source.failure, readAt: source.readAt }
      : records.failure !== null
        ? { failure: records.failure, readAt: records.readAt }
        : null;

  return (
    <>
      {readFailure === null ? null : (
        <ReadFailureAlert
          since={readFailure.failure.since}
          readAt={readFailure.readAt}
          error={readFailure.failure.error}
        />
      )}
      {data === undefined && source.failure === null ? (
        <Progress value={null} label="원천을 읽는 중" />
      ) : null}
      {headerFailure === null ? null : (
        <FailureAlert
          title="동작하지 못했습니다"
          message={headerFailure.message}
          requestId={headerFailure.requestId}
        />
      )}
      {ended ? (
        <Alert tone="info" title="이미 끝난 동기화입니다">
          취소하지 않았습니다. 그 사이에 동기화가 끝났고, 아래 기록이 지금의 결과입니다.
        </Alert>
      ) : null}
      {data === undefined ? null : (
        <SourceDetail
          source={data}
          records={records.data ?? null}
          now={source.readAt ?? new Date()}
          pending={header.pending}
          tab={view}
          settings={<SourceSettings source={data} onSaved={refresh} />}
          handlers={{
            onSync: () => {
              open("sync");
            },
            onCancel: () => {
              setCancelTarget(running?.id ?? null);
              open("cancel");
            },
            onPause: () => {
              doHeader(requests.pause);
            },
            onResume: () => {
              doHeader(requests.resume);
            },
            onDelete: () => {
              open("delete");
            },
            onRestore: () => {
              doHeader(requests.restore);
            },
          }}
        />
      )}
      {data === undefined || dialog === null ? null : dialog === "sync" ? (
        <SyncDialog
          name={data.name}
          folder={folderOf(data)}
          pending={dialogAction.pending}
          failure={dialogAction.failure}
          onStart={(options: SyncOptions) => {
            confirm(() => requests.sync(options));
          }}
          onClose={close}
        />
      ) : dialog === "cancel" ? (
        <CancelSyncDialog
          name={data.name}
          nextRun={data.next_run_at === null ? null : monthDayTime(data.next_run_at)}
          pending={dialogAction.pending}
          failure={dialogAction.failure}
          onConfirm={() => {
            if (cancelTarget === null) {
              // 창을 연 때 이미 도는 동기화가 없었다. 끝났다고 알리고 다시 읽은 결과를 보인다.
              setDialog(null);
              setEnded(true);
              refresh();
              return;
            }
            void dialogAction
              .run(() => requests.cancel(cancelTarget))
              .then((failure) => {
                if (failure === null) {
                  setDialog(null);
                } else if (failure.problem?.code === "sync_not_running") {
                  // 그 사이에 동기화가 끝났다. 창을 닫고 다시 읽은 결과를 보이며 사람의 말로 알린다.
                  dialogAction.clear();
                  setDialog(null);
                  setEnded(true);
                }
                refresh();
              });
          }}
          onClose={close}
        />
      ) : (
        <DeleteSourceDialog
          name={data.name}
          documents={data.documents.total}
          pull={data.kind === "pull"}
          pending={dialogAction.pending}
          failure={dialogAction.failure}
          onConfirm={() => {
            confirm(requests.remove);
          }}
          onClose={close}
        />
      )}
    </>
  );
}

interface SourcePageProps {
  readonly name: string;
  /** 어느 탭의 주소인가. 기본은 동기화 기록(`/sources/<이름>`)이고, 설정은 `/sources/<이름>/settings` 다. */
  readonly view?: SourceTab;
}

export function SourcePage({ name, view = "records" }: SourcePageProps) {
  return (
    <AdminScreen current="sources">
      <Content key={name} name={name} view={view} />
    </AdminScreen>
  );
}
