"use client";

// 그룹 목록 화면(`/groups`, group-kb 명세 "화면", 그려 둔 보드 group-list, group-create, group-edit, group-delete-denied, group-delete).
// 그룹마다 이름과 설명, 든 지식베이스, 문서와 원천의 수를 보고, 그룹을 생성하고, 이름과 설명을 수정하고, 비어 있는 그룹을 삭제한다.
// 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다.
//
// 쓰기 요청은 창마다 부품이 들고 하나씩 보낸다. 창은 성공하면 닫히고 목록을 서버에서 다시 읽는다. 생성하면 그 그룹의 화면으로 옮긴다.

import { Button } from "@rag-engine/ui";
import { useState } from "react";
import { goTo } from "../../api/session";
import { createGroup, type Group, updateGroup } from "../../api/groups";
import { NAME_RULE, issuesOf, type GroupIssues } from "../../format/groups";
import { useGroupAction, useGroups } from "../../hooks/queries/groups";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { GroupFormDialog, type GroupFormValue } from "../organisms/GroupDialogs";
import { GroupsView } from "../organisms/GroupsView";
import { AdminScreen } from "./AdminScreen";
import { GroupDelete } from "./GroupDelete";

const EMPTY: GroupFormValue = { name: "", description: "" };

/** 이름 칸이 비었는가. 서버에 보내기 전에 화면이 먼저 알린다(서버도 같은 규칙으로 422 를 낸다). */
function blankName(value: GroupFormValue): GroupIssues | null {
  return value.name.trim() === "" ? { name: NAME_RULE } : null;
}

function CreateDialog({ onClose }: { readonly onClose: () => void }) {
  const action = useGroupAction();
  const [value, setValue] = useState<GroupFormValue>(EMPTY);
  const [issues, setIssues] = useState<GroupIssues>({});

  const submit = (): void => {
    // 생성은 되풀이하면 같은 이름이 겹쳐 거절당한다. 단추는 요청 중에 막혀 있지만 제출 이벤트가 겹쳐 와도 하나만 보낸다.
    if (action.pending) {
      return;
    }
    const blank = blankName(value);
    if (blank !== null) {
      setIssues(blank);
      return;
    }
    setIssues({});
    void action
      .run(() => createGroup({ name: value.name.trim(), description: value.description }))
      .then((result) => {
        if ("value" in result) {
          // 서버에는 이미 만들어졌다. 그 그룹의 화면으로 옮긴다(옮기면 화면이 서버에서 다시 읽는다).
          goTo(`/groups/${result.value.id}`);
        } else {
          setIssues(issuesOf(result));
        }
      });
  };

  return (
    <GroupFormDialog
      mode={{ kind: "create" }}
      value={value}
      onChange={(next) => {
        setValue(next);
        setIssues({});
      }}
      issues={issues}
      pending={action.pending}
      failure={action.failure}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}

interface EditDialogProps {
  readonly group: Group;
  readonly onSaved: () => void;
  readonly onClose: () => void;
}

function EditDialog({ group, onSaved, onClose }: EditDialogProps) {
  const action = useGroupAction();
  const [value, setValue] = useState<GroupFormValue>({
    name: group.name,
    description: group.description,
  });
  const [issues, setIssues] = useState<GroupIssues>({});

  const submit = (): void => {
    if (action.pending) {
      return;
    }
    const blank = blankName(value);
    if (blank !== null) {
      setIssues(blank);
      return;
    }
    setIssues({});
    // 고친 칸만 보낸다. 다른 운영자가 그사이 고친 다른 칸을 덮어쓰지 않게 하려는 것이다.
    const name = value.name.trim();
    const changes = {
      ...(name === group.name ? {} : { name }),
      ...(value.description === group.description ? {} : { description: value.description }),
    };
    if (Object.keys(changes).length === 0) {
      onClose();
      return;
    }
    void action
      .run(() => updateGroup(group.id, changes))
      .then((result) => {
        if ("value" in result) {
          onSaved();
        } else {
          setIssues(issuesOf(result));
        }
      });
  };

  return (
    <GroupFormDialog
      mode={{ kind: "edit", uuid: group.id }}
      value={value}
      onChange={(next) => {
        setValue(next);
        setIssues({});
      }}
      issues={issues}
      pending={action.pending}
      failure={action.failure}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}

/** 지금 열려 있는 창. */
type Overlay =
  | { readonly kind: "create" }
  | { readonly kind: "edit"; readonly group: Group }
  | { readonly kind: "delete"; readonly group: Group };

function Content() {
  const groups = useGroups();
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const close = (): void => {
    setOverlay(null);
  };
  const closeAndRefresh = (): void => {
    groups.refresh();
    close();
  };

  return (
    <>
      <ScreenHeader
        title="그룹"
        description="문서가 속하는 묶음입니다. 원천과 올린 파일은 그룹 하나에 문서를 넣고, 그룹을 지식베이스에 넣으면 그 문서가 검색됩니다."
        action={
          <Button
            variant="primary"
            onClick={() => {
              setOverlay({ kind: "create" });
            }}
          >
            그룹 생성
          </Button>
        }
      />
      {groups.failure === null ? null : (
        <ReadFailureAlert
          since={groups.failure.since}
          readAt={groups.readAt}
          error={groups.failure.error}
        />
      )}
      <GroupsView
        groups={groups.data ?? null}
        reading={groups.failure === null}
        onEdit={(group) => {
          setOverlay({ kind: "edit", group });
        }}
        onDelete={(group) => {
          setOverlay({ kind: "delete", group });
        }}
      />
      {overlay?.kind === "create" ? <CreateDialog onClose={close} /> : null}
      {overlay?.kind === "edit" ? (
        <EditDialog group={overlay.group} onSaved={closeAndRefresh} onClose={close} />
      ) : null}
      {overlay?.kind === "delete" ? (
        <GroupDelete
          id={overlay.group.id}
          name={overlay.group.name}
          onDeleted={closeAndRefresh}
          onClose={close}
        />
      ) : null}
    </>
  );
}

export function GroupsPage() {
  return (
    <AdminScreen current="groups">
      <Content />
    </AdminScreen>
  );
}
