"use client";

// 지식베이스 목록 화면(`/knowledge-bases`, group-kb 명세 "화면", 그려 둔 보드 kb-list, kb-create). 지식베이스마다 이름과 설명, 든 그룹,
// 문서와 조각의 수, 현재 색인 버전을 보고, 지식베이스를 생성하고 삭제한다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다.
//
// 쓰기 요청은 창 부품이 들고 하나씩 보낸다. 생성이 성공하면 그 지식베이스의 화면으로 옮긴다(옮기면 화면이 서버에서 다시 읽는다).
// 줄의 ⋯ 메뉴에서 "삭제" 를 고르면 확인 창(화면 24)이 열리고, 성공하면 창을 닫고 목록을 다시 읽는다. 이름과 설정의 수정은 지식베이스
// 하나 화면이 한다(메뉴의 "수정" 은 그 화면으로 가는 링크다).

import { Button } from "@rag-engine/ui";
import { useCallback, useState } from "react";
import {
  createKnowledgeBase,
  type Installation,
  type KnowledgeBaseSummary,
} from "../../api/knowledgeBases";
import { goTo } from "../../api/session";
import {
  initialForm,
  issuesOf,
  type KnowledgeBaseForm,
  type KnowledgeBaseIssues,
  knowledgeBaseHref,
  requestOf,
} from "../../format/knowledgeBases";
import { useGroups } from "../../hooks/queries/groups";
import { useKnowledgeBaseAction, useKnowledgeBaseList } from "../../hooks/queries/knowledgeBases";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { KnowledgeBaseCreateDialog } from "../organisms/KnowledgeBaseCreateDialog";
import { KnowledgeBasesView } from "../organisms/KnowledgeBasesView";
import { useAttentionRefresh } from "../../hooks/queries/evaluations/attention";
import { AdminScreen } from "./AdminScreen";
import { KnowledgeBaseDelete } from "./KnowledgeBaseDelete";

function CreateDialog({
  installation,
  onClose,
}: {
  readonly installation: Installation;
  readonly onClose: () => void;
}) {
  const action = useKnowledgeBaseAction();
  const groups = useGroups();
  const [form, setForm] = useState<KnowledgeBaseForm>(() => initialForm(installation));
  const [issues, setIssues] = useState<KnowledgeBaseIssues>({});

  // 다른 운영자가 그룹을 지우면 그 그룹은 다시 읽은 목록에서 빠진다. 고른 채 남은 그 UUID 를 요청에 실으면 서버가 거절하므로,
  // 창에 보이는 칩과 요청에는 지금 목록에 있는 그룹만 쓴다. 목록을 아직 읽지 못했으면 고를 수 없어 고른 그룹도 없다.
  const known = groups.data;
  const current: KnowledgeBaseForm =
    known === undefined
      ? form
      : { ...form, groups: form.groups.filter((id) => known.some((group) => group.id === id)) };

  const submit = (): void => {
    // 생성은 되풀이하면 같은 이름이 겹쳐 거절당한다. 단추는 요청 중에 막혀 있지만 제출 이벤트가 겹쳐 와도 하나만 보낸다.
    if (action.pending) {
      return;
    }
    const request = requestOf(current);
    if ("issues" in request) {
      setIssues(request.issues);
      return;
    }
    setIssues({});
    void action
      .run(() => createKnowledgeBase(request.body))
      .then((result) => {
        if ("value" in result) {
          // 서버에는 이미 만들어졌다. 그 지식베이스의 화면으로 옮긴다.
          goTo(knowledgeBaseHref(result.value.id));
        } else {
          setIssues(issuesOf(result));
        }
      });
  };

  return (
    <KnowledgeBaseCreateDialog
      installation={installation}
      groups={groups.data ?? null}
      groupsStatus={
        groups.data !== undefined ? undefined : groups.failure === null ? "reading" : "failed"
      }
      value={current}
      onChange={(next) => {
        setForm(next);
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

function Content() {
  const refreshAttention = useAttentionRefresh();
  const list = useKnowledgeBaseList();
  const [creating, setCreating] = useState(false);
  const [deleting, setDeleting] = useState<KnowledgeBaseSummary | null>(null);
  const installation = list.data?.installation;
  // 그 지식베이스의 평가 일정이 함께 지워져 "확인 필요"가 없어질 수 있다. 삭제 창의 effect 가 이 함수에 기대므로 고정한다.
  const refreshList = list.refresh;
  const refreshAfterDeletion = useCallback(() => {
    refreshList();
    refreshAttention();
  }, [refreshList, refreshAttention]);

  return (
    <>
      <ScreenHeader
        title="지식베이스"
        description="지식베이스마다 넣은 그룹의 문서로 색인을 만듭니다. 검색은 지식베이스 하나를 골라 찾습니다."
        action={
          <Button
            variant="primary"
            // 청킹의 처음 값과 고를 전략은 목록 응답이 싣는 설치의 값이라, 목록을 읽기 전에는 창을 열 수 없다.
            disabled={installation === undefined}
            onClick={() => {
              setCreating(true);
            }}
          >
            지식베이스 생성
          </Button>
        }
      />
      {list.failure === null ? null : (
        <ReadFailureAlert
          since={list.failure.since}
          readAt={list.readAt}
          error={list.failure.error}
        />
      )}
      <KnowledgeBasesView
        knowledgeBases={list.data?.knowledgeBases ?? null}
        reading={list.failure === null}
        onDelete={setDeleting}
      />
      {deleting === null ? null : (
        <KnowledgeBaseDelete
          key={deleting.id}
          id={deleting.id}
          name={deleting.name}
          onDeleted={() => {
            setDeleting(null);
            refreshAfterDeletion();
          }}
          onUnfinished={refreshAfterDeletion}
          onClose={() => {
            setDeleting(null);
          }}
        />
      )}
      {creating && installation !== undefined ? (
        <CreateDialog
          installation={installation}
          onClose={() => {
            setCreating(false);
          }}
        />
      ) : null}
    </>
  );
}

export function KnowledgeBasesPage() {
  return (
    <AdminScreen current="knowledgeBases">
      <Content />
    </AdminScreen>
  );
}
