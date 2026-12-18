"use client";

// 그룹 하나의 화면(`/groups/<UUID>`, group-kb 명세 "화면", 그려 둔 보드 group). 이름과 설명과 UUID, 든 지식베이스, 문서와 원천의 수,
// 설정(이름과 설명 수정), 삭제를 보인다. 이름을 수정해도 주소가 그대로다(UUID 로 가리킨다). 없는 UUID 의 주소를 열면 "그룹을 찾을 수
// 없습니다" 와 목록으로 가는 링크를 보인다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다.
//
// 설정의 칸은 서버에서 읽은 값에서 시작하고, 사람이 고친 칸만 그 값을 따로 든다. 고치지 않은 칸은 주기 읽기가 가져온 최신 값을
// 따라간다. 저장하면 읽은 값과 다른 칸만 보내고, 응답으로 화면의 값을 바꾼 뒤 칸을 다시 읽은 값에 맞춘다. 삭제는 목록 화면과 같은 순서(`GroupDelete`)를 거치고 지우면 목록으로 간다.

import { useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import { type GroupDetail, updateGroup } from "../../api/groups";
import { goTo } from "../../api/session";
import { isGone, isUuidShape, NAME_RULE, issuesOf, type GroupIssues } from "../../format/groups";
import { useGroup, useGroupAction } from "../../hooks/queries/groups";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { GroupDetailView, type GroupSettingsValue } from "../organisms/GroupDetailView";
import { GroupNotFound } from "../organisms/GroupNotFound";
import { AdminScreen } from "./AdminScreen";
import { GroupDelete } from "./GroupDelete";

interface LoadedProps {
  readonly group: GroupDetail;
  /** 서버가 돌려준 바뀐 그룹을 화면의 값으로 둔다. */
  readonly onSaved: (group: GroupDetail) => void;
}

function Loaded({ group, onSaved }: LoadedProps) {
  const action = useGroupAction();
  // 사람이 고친 칸의 값. 칸마다 따로 든다. 건드리지 않은 칸은 없고, 그 칸은 주기 읽기가 가져온 최신 값을
  // 보인다(이름만 고치는 사이 다른 운영자가 바꾼 설명이 저장 때 옛 값으로 되돌아가지 않게 한다).
  const [edited, setEdited] = useState<Partial<GroupSettingsValue>>({});
  const [issues, setIssues] = useState<GroupIssues>({});
  const [deleting, setDeleting] = useState(false);

  const read: GroupSettingsValue = { name: group.name, description: group.description };
  const settings: GroupSettingsValue = {
    name: edited.name ?? read.name,
    description: edited.description ?? read.description,
  };
  const dirty = settings.name !== read.name || settings.description !== read.description;

  const save = (): void => {
    if (action.pending) {
      return;
    }
    const name = settings.name.trim();
    if (name === "") {
      setIssues({ name: NAME_RULE });
      return;
    }
    setIssues({});
    // 고친 칸만 보낸다. 다른 운영자가 그사이 고친 다른 칸을 덮어쓰지 않게 하려는 것이다.
    const changes = {
      ...(name === read.name ? {} : { name }),
      ...(settings.description === read.description ? {} : { description: settings.description }),
    };
    if (Object.keys(changes).length === 0) {
      setEdited({});
      return;
    }
    void action
      .run(() => updateGroup(group.id, changes))
      .then((result) => {
        if ("value" in result) {
          setEdited({});
          onSaved(result.value);
        } else {
          setIssues(issuesOf(result));
        }
      });
  };

  return (
    <>
      <GroupDetailView
        group={group}
        settings={settings}
        onSettings={(next) => {
          // 값이 바뀐 칸만 고친 칸으로 든다.
          setEdited((before) => ({
            ...before,
            ...(next.name === settings.name ? {} : { name: next.name }),
            ...(next.description === settings.description ? {} : { description: next.description }),
          }));
          setIssues({});
        }}
        issues={issues}
        saving={action.pending}
        saveFailure={action.failure}
        dirty={dirty}
        onSave={save}
        onReset={() => {
          setEdited({});
          setIssues({});
          action.clear();
        }}
        onDelete={() => {
          setDeleting(true);
        }}
      />
      {deleting ? (
        <GroupDelete
          id={group.id}
          name={group.name}
          onDeleted={() => {
            goTo("/groups");
          }}
          onClose={() => {
            setDeleting(false);
          }}
        />
      ) : null}
    </>
  );
}

function Content({ id }: { readonly id: string }) {
  const group = useGroup(id);
  const error = group.failure?.error;
  // 처음 읽을 때 없던 그룹도, 화면을 연 사이 삭제된 그룹도 같은 안내 화면이다(낡은 값을 남기지 않는다).
  if (isGone(error instanceof RequestFailure ? error : null)) {
    return <GroupNotFound />;
  }
  if (group.data === undefined) {
    if (group.failure !== null) {
      const { message, requestId } = describeFailure(group.failure.error);
      return (
        <FailureAlert title="그룹을 읽지 못했습니다" message={message} requestId={requestId} />
      );
    }
    return <p className="text-body text-text-muted">그룹을 읽는 중입니다.</p>;
  }
  return (
    <>
      {group.failure === null ? null : (
        <ReadFailureAlert
          since={group.failure.since}
          readAt={group.readAt}
          error={group.failure.error}
        />
      )}
      <Loaded group={group.data} onSaved={group.set} />
    </>
  );
}

export function GroupPage({ id }: { readonly id: string }) {
  return (
    <AdminScreen current="groups">
      {isUuidShape(id) ? <Content id={id} /> : <GroupNotFound />}
    </AdminScreen>
  );
}
