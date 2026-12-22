"use client";

// 지식베이스 하나의 화면(`/knowledge-bases/<UUID>`, group-kb 명세 "화면", 그려 둔 보드 kb-page). 이름과 설명과 UUID, 색인(재색인 경고와
// 시작, 진행), 든 그룹, 설정, 설치가 정하는 것을 보인다. 이름을 수정해도 주소가 그대로다(UUID 로 가리킨다). 없는 UUID 의 주소를 열면
// "지식베이스를 찾을 수 없습니다" 와 목록으로 가는 링크를 보인다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다. 재색인이 도는
// 동안은 5초마다 다시 읽어 진행 줄이 움직이고, 끝나면 경고가 사라진다.
//
// "재색인 시작" 은 이 지식베이스의 UUID 로 부른다. 눌러서 성공하든 실패하든(다른 운영자가 먼저 시작했으면 409 로 거절된다) 화면을
// 서버에서 바로 다시 읽어 지금의 상태를 보인다.
//
// 설정 절의 칸은 고친 칸만 이 화면이 든다(`edits`). 고치지 않은 칸은 서버에서 마지막으로 읽은 값이 그대로 보이므로, 그사이 다른
// 운영자가 고친 칸은 다음 읽기에서 새 값으로 바뀐다. "저장" 은 고친 칸만 요청에 싣고(그래서 그 다른 칸을 덮어쓰지 않는다), 성공하면
// 서버가 돌려준 지식베이스를 그대로 화면의 값으로 둔다(재색인 경고도 그 값으로 선다). "되돌리기" 는 고친 칸을 버려 마지막으로 읽은
// 값으로 돌아간다.
//
// "그룹 넣기" 는 창을 열어 넣을 그룹을 여럿 고르게 하고, 고른 그룹마다 넣는 요청을 하나씩 차례로 보낸다. 전부 들어가면 창을 닫고
// 화면을 다시 읽는다. 일부가 실패하면 창을 연 채 실패한 그룹의 이름과 까닭을 보이고, 지식베이스가 삭제됐으면 거기서 멈춘다. 다 넣지
// 못한 채 끝나면(일부만 넣었거나, 모두 실패했거나, 삭제됐거나, 응답이 끊겼거나) 창은 두고 뒤 화면을 다시 읽고, 실패가 있으면 그룹
// 목록도 다시 읽는다.
//
// 든 그룹 줄의 "빼기" 는 확인 창(화면 23)을 연다. 창은 열 때 지식베이스 하나를 서버에서 다시 읽어 그 그룹의 문서 수와 조각 수를
// 보이고(읽는 동안과 읽지 못했을 때는 "그룹 빼기" 를 누를 수 없다), 누르면 빼는 요청을 보낸다. 성공하면 창을 닫고 화면을 다시
// 읽는다. 실패하면 창이 열린 채 위쪽 알림에 까닭이 서고, 그 사이 지식베이스가 삭제됐으면(창을 열 때 읽다가 알았든, 빼다가
// 알았든) 삭제됐다는 알림을 보이며 뒤 화면을 다시 읽어 "찾을 수 없습니다" 화면이 서게 한다.
//
// 삭제 절의 "지식베이스 삭제" 는 확인 창(화면 24)을 연다(순서는 `KnowledgeBaseDelete`). 성공하면 지식베이스 목록으로 간다.

import { useEffect, useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import {
  addKnowledgeBaseGroup,
  type KnowledgeBaseDetail,
  type KnowledgeBaseGroup,
  readKnowledgeBase,
  removeKnowledgeBaseGroup,
  startReindex,
  updateKnowledgeBase,
} from "../../api/knowledgeBases";
import { goTo } from "../../api/session";
import {
  type AddGroupFailure,
  addGroupMessage,
  editsOf,
  isEdited,
  isGone,
  isUuidShape,
  issuesOf,
  KNOWLEDGE_BASE_DELETED,
  type KnowledgeBaseIssues,
  removeGroupMessage,
  type SettingsEdits,
  type SettingsForm,
  settingsFormOf,
  shownForm,
  updateRequestOf,
} from "../../format/knowledgeBases";
import { useGroups } from "../../hooks/queries/groups";
import { useKnowledgeBase, useKnowledgeBaseAction } from "../../hooks/queries/knowledgeBases";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { KnowledgeBaseAddGroupDialog } from "../organisms/KnowledgeBaseAddGroupDialog";
import { KnowledgeBaseDetailView } from "../organisms/KnowledgeBaseDetailView";
import { KnowledgeBaseNotFound } from "../organisms/KnowledgeBaseNotFound";
import {
  KnowledgeBaseRemoveGroupDialog,
  type RemovalCounts,
  type RemovalStatus,
} from "../organisms/KnowledgeBaseRemoveGroupDialog";
import { AdminScreen } from "./AdminScreen";
import { KnowledgeBaseDelete } from "./KnowledgeBaseDelete";

function AddGroupDialog({
  knowledgeBase,
  onDone,
  onUnfinished,
  onClose,
}: {
  readonly knowledgeBase: KnowledgeBaseDetail;
  /** 고른 그룹을 모두 넣었다. 창을 닫고 화면을 서버에서 다시 읽게 한다. */
  readonly onDone: () => void;
  /** 다 넣지 못한 채 끝났다(일부만 넣었거나, 모두 실패했거나, 삭제됐다). 창은 열린 채 두고 뒤 화면만 다시 읽게 한다. */
  readonly onUnfinished: () => void;
  readonly onClose: () => void;
}) {
  const groups = useGroups();
  const [selected, setSelected] = useState<readonly string[]>([]);
  const [added, setAdded] = useState<readonly string[]>([]);
  const [failures, setFailures] = useState<readonly AddGroupFailure[]>([]);
  const [alert, setAlert] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  // 이미 든 그룹은 서버가 준 소속과 이 창에서 방금 넣은 그룹이다. 다른 운영자가 그룹을 지워 목록에서 빠졌으면 고른 채 남은 그
  // UUID 를 요청에 싣지 않는다. 목록을 아직 읽지 못했으면 고를 수 없어 고른 그룹도 없다.
  const memberIds = [...knowledgeBase.groups.map((group) => group.id), ...added];
  const known = groups.data;
  const chosen =
    known === undefined
      ? []
      : selected.filter(
          (groupId) => !memberIds.includes(groupId) && known.some((group) => group.id === groupId),
        );

  const submit = async (): Promise<void> => {
    // 제출이 겹쳐 와도 요청 한 줄만 간다.
    if (pending || known === undefined || chosen.length === 0) {
      return;
    }
    setPending(true);
    setFailures([]);
    setAlert(null);
    const done: string[] = [];
    const failed: AddGroupFailure[] = [];
    let gone = false;
    try {
      // 고른 순서대로 하나씩 보낸다. 지식베이스가 삭제됐으면 남은 그룹도 넣을 수 없어 거기서 멈춘다.
      for (const groupId of chosen) {
        try {
          await addKnowledgeBaseGroup(knowledgeBase.id, groupId);
          done.push(groupId);
        } catch (error: unknown) {
          if (!(error instanceof RequestFailure)) {
            throw error;
          }
          if (error.problem?.code === "knowledge_base_not_found") {
            gone = true;
            break;
          }
          failed.push({
            groupId,
            name: known.find((group) => group.id === groupId)?.name ?? groupId,
            message: addGroupMessage(error),
          });
        }
      }
    } finally {
      setPending(false);
    }
    setAdded((before) => [...before, ...done]);
    setSelected((before) => before.filter((groupId) => !done.includes(groupId)));
    if (!gone && failed.length === 0) {
      onDone();
      return;
    }
    setFailures(failed);
    setAlert(gone ? KNOWLEDGE_BASE_DELETED : null);
    // 다 넣지 못한 채 끝났으면 서버의 지금 상태를 모른다(일부를 넣었거나, 삭제됐거나, 응답이 끊겨 서버는 이미 넣었을 수 있다).
    // 뒤 화면을 다시 읽어 맞추고(삭제됐으면 "찾을 수 없습니다" 화면이 선다), 실패가 있으면 그룹 목록도 다시 읽어 그 사이 지워진
    // 그룹을 고를 수 없게 한다.
    onUnfinished();
    if (failed.length > 0) {
      groups.refresh();
    }
  };

  return (
    <KnowledgeBaseAddGroupDialog
      knowledgeBaseName={knowledgeBase.name}
      groups={known ?? null}
      groupsStatus={
        known !== undefined ? undefined : groups.failure === null ? "reading" : "failed"
      }
      memberIds={memberIds}
      value={chosen}
      onChange={(next) => {
        setSelected(next);
        setFailures([]);
        setAlert(null);
      }}
      pending={pending}
      failures={failures}
      alert={alert}
      onSubmit={() => {
        void submit();
      }}
      onClose={onClose}
    />
  );
}

function RemoveGroupDialog({
  knowledgeBase,
  group,
  onDone,
  onUnfinished,
  onClose,
}: {
  readonly knowledgeBase: KnowledgeBaseDetail;
  readonly group: KnowledgeBaseGroup;
  /** 그룹을 뺐다. 창을 닫고 화면을 서버에서 다시 읽게 한다. */
  readonly onDone: () => void;
  /** 지금의 서버 상태를 화면이 모른다(지식베이스가 삭제됐거나, 이미 뺀 그룹이다). 창은 두고 뒤 화면만 다시 읽게 한다. */
  readonly onUnfinished: () => void;
  readonly onClose: () => void;
}) {
  // 문서 수와 조각 수는 창을 열 때 지식베이스 하나를 다시 읽어 그 응답의 `groups` 에서 얻는다(화면이 마지막으로 읽은 값은 그사이
  // 달라졌을 수 있다). 읽는 동안에는 수도 상태도 없다.
  const [counts, setCounts] = useState<RemovalCounts | null>(null);
  const [status, setStatus] = useState<RemovalStatus>("reading");
  const [alert, setAlert] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const knowledgeBaseId = knowledgeBase.id;
  const groupId = group.id;

  useEffect(() => {
    let current = true;
    void readKnowledgeBase(knowledgeBaseId).then(
      (read) => {
        if (!current) {
          return;
        }
        const found = read.groups.find((member) => member.id === groupId);
        if (found === undefined) {
          // 다른 운영자가 먼저 뺐다. 뺄 것이 없고, 뒤 화면의 든 그룹 목록은 낡았으니 다시 읽는다.
          setStatus("removed");
          onUnfinished();
          return;
        }
        setCounts({ documents: found.document_count, chunks: found.chunk_count });
      },
      (error: unknown) => {
        if (!current) {
          return;
        }
        setStatus("failed");
        if (isGone(error instanceof RequestFailure ? error : null)) {
          setAlert(KNOWLEDGE_BASE_DELETED);
          onUnfinished();
        }
      },
    );
    return () => {
      current = false;
    };
  }, [knowledgeBaseId, groupId, onUnfinished]);

  const submit = async (): Promise<void> => {
    // 제출이 겹쳐 와도 요청 한 줄만 간다. 수를 읽기 전에는 무엇이 지워지는지 모르므로 보내지 않는다.
    if (pending || counts === null) {
      return;
    }
    setPending(true);
    setAlert(null);
    let failure: RequestFailure | null = null;
    try {
      await removeKnowledgeBaseGroup(knowledgeBaseId, groupId);
    } catch (error: unknown) {
      if (!(error instanceof RequestFailure)) {
        throw error;
      }
      failure = error;
    } finally {
      setPending(false);
    }
    if (failure === null) {
      onDone();
      return;
    }
    setAlert(removeGroupMessage(failure));
    if (isGone(failure)) {
      // 삭제됐다는 알림만 두지 않고 뒤 화면도 다시 읽어 "찾을 수 없습니다" 화면이 서게 한다.
      onUnfinished();
    }
  };

  return (
    <KnowledgeBaseRemoveGroupDialog
      knowledgeBaseName={knowledgeBase.name}
      groupName={group.name}
      counts={counts}
      status={status}
      pending={pending}
      alert={alert}
      onSubmit={() => {
        void submit();
      }}
      onClose={onClose}
    />
  );
}

function Content({ id }: { readonly id: string }) {
  const knowledgeBase = useKnowledgeBase(id);
  const action = useKnowledgeBaseAction();
  const save = useKnowledgeBaseAction();
  const [edits, setEdits] = useState<SettingsEdits>({});
  // 보내기 전에 화면이 먼저 본 칸의 말. 서버가 거절한 말은 `save.failure` 에서 푼다.
  const [localIssues, setLocalIssues] = useState<KnowledgeBaseIssues>({});
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<KnowledgeBaseGroup | null>(null);
  const [deleting, setDeleting] = useState(false);
  // 거절된 뒤 읽기가 다른 운영자의 재색인을 보이면 옛 거절은 맞지 않는다. 화면이 알림을 가리는 데 그치면 그 재색인이 끝나는
  // 순간 옛 알림이 되살아나므로, 진행 줄이 서는 때 페이지가 그 실패를 걷는다.
  const building = (knowledgeBase.data?.building ?? null) !== null;
  const { failure: rejection, clear: clearRejection } = action;
  useEffect(() => {
    if (building && rejection !== null) {
      clearRejection();
    }
  }, [building, rejection, clearRejection]);
  const error = knowledgeBase.failure?.error;
  // 처음 읽을 때 없던 지식베이스도, 화면을 연 사이 삭제된 지식베이스도 같은 안내 화면이다(낡은 값을 남기지 않는다).
  if (isGone(error instanceof RequestFailure ? error : null)) {
    return <KnowledgeBaseNotFound />;
  }
  if (knowledgeBase.data === undefined) {
    if (knowledgeBase.failure !== null) {
      const { message, requestId } = describeFailure(knowledgeBase.failure.error);
      return (
        <FailureAlert
          title="지식베이스를 읽지 못했습니다"
          message={message}
          requestId={requestId}
        />
      );
    }
    return <p className="text-body text-text-muted">지식베이스를 읽는 중입니다.</p>;
  }
  const baseline = settingsFormOf(knowledgeBase.data);
  const changeSettings = (next: SettingsForm): void => {
    setEdits(editsOf(baseline, next));
    setLocalIssues({});
    save.clear();
  };
  const revertSettings = (): void => {
    setEdits({});
    setLocalIssues({});
    save.clear();
  };
  const saveSettings = (): void => {
    if (save.pending || !isEdited(edits)) {
      return;
    }
    const request = updateRequestOf(baseline, edits);
    if ("issues" in request) {
      setLocalIssues(request.issues);
      return;
    }
    if (Object.keys(request.body).length === 0) {
      // 고친 값이 읽은 값과 같은 수이면(`0.30` 과 `0.3`) 보낼 것이 없다.
      revertSettings();
      return;
    }
    void save
      .run(() => updateKnowledgeBase(id, request.body))
      .then((result) => {
        if (!(result instanceof RequestFailure)) {
          knowledgeBase.set(result.value);
          setEdits({});
        }
      });
  };
  const start = (): void => {
    if (action.pending) {
      return;
    }
    void action
      .run(() => startReindex(id))
      .then(() => {
        knowledgeBase.refresh();
      });
  };
  return (
    <>
      {knowledgeBase.failure === null ? null : (
        <ReadFailureAlert
          since={knowledgeBase.failure.since}
          readAt={knowledgeBase.readAt}
          error={knowledgeBase.failure.error}
        />
      )}
      <KnowledgeBaseDetailView
        knowledgeBase={knowledgeBase.data}
        settings={{
          form: shownForm(baseline, edits),
          edited: isEdited(edits),
          issues: save.failure === null ? localIssues : issuesOf(save.failure),
          pending: save.pending,
          failure: save.failure,
          onChange: changeSettings,
          onSave: saveSettings,
          onRevert: revertSettings,
        }}
        reindexPending={action.pending}
        reindexFailure={action.failure}
        onStartReindex={start}
        onAddGroups={() => {
          setAdding(true);
        }}
        onRemoveGroup={setRemoving}
        onDelete={() => {
          setDeleting(true);
        }}
      />
      {deleting ? (
        <KnowledgeBaseDelete
          id={id}
          name={knowledgeBase.data.name}
          onDeleted={() => {
            goTo("/knowledge-bases");
          }}
          onUnfinished={knowledgeBase.refresh}
          onClose={() => {
            setDeleting(false);
          }}
        />
      ) : null}
      {adding ? (
        <AddGroupDialog
          knowledgeBase={knowledgeBase.data}
          onDone={() => {
            setAdding(false);
            knowledgeBase.refresh();
          }}
          onUnfinished={knowledgeBase.refresh}
          onClose={() => {
            setAdding(false);
          }}
        />
      ) : null}
      {removing === null ? null : (
        <RemoveGroupDialog
          key={removing.id}
          knowledgeBase={knowledgeBase.data}
          group={removing}
          onDone={() => {
            setRemoving(null);
            knowledgeBase.refresh();
          }}
          onUnfinished={knowledgeBase.refresh}
          onClose={() => {
            setRemoving(null);
          }}
        />
      )}
    </>
  );
}

export function KnowledgeBasePage({ id }: { readonly id: string }) {
  return (
    <AdminScreen current="knowledgeBases">
      {isUuidShape(id) ? <Content key={id} id={id} /> : <KnowledgeBaseNotFound />}
    </AdminScreen>
  );
}
