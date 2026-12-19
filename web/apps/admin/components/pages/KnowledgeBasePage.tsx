"use client";

// 지식베이스 하나의 화면(`/knowledge-bases/<UUID>`, group-kb 명세 "화면", 그려 둔 보드 kb-page). 이름과 설명과 UUID, 색인(재색인 경고와
// 시작, 진행), 든 그룹, 설정, 설치가 정하는 것을 보인다. 이름을 수정해도 주소가 그대로다(UUID 로 가리킨다). 없는 UUID 의 주소를 열면
// "지식베이스를 찾을 수 없습니다" 와 목록으로 가는 링크를 보인다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다. 재색인이 도는
// 동안은 5초마다 다시 읽어 진행 줄이 움직이고, 끝나면 경고가 사라진다.
//
// "재색인 시작" 은 이 지식베이스의 UUID 로 부른다. 눌러서 성공하든 실패하든(다른 운영자가 먼저 시작했으면 409 로 거절된다) 화면을
// 서버에서 바로 다시 읽어 지금의 상태를 보인다.

import { useEffect } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import { startReindex } from "../../api/knowledgeBases";
import { isGone, isUuidShape } from "../../format/knowledgeBases";
import { useKnowledgeBase, useKnowledgeBaseAction } from "../../hooks/queries/knowledgeBases";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { KnowledgeBaseDetailView } from "../organisms/KnowledgeBaseDetailView";
import { KnowledgeBaseNotFound } from "../organisms/KnowledgeBaseNotFound";
import { AdminScreen } from "./AdminScreen";

function Content({ id }: { readonly id: string }) {
  const knowledgeBase = useKnowledgeBase(id);
  const action = useKnowledgeBaseAction();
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
        reindexPending={action.pending}
        reindexFailure={action.failure}
        onStartReindex={start}
      />
    </>
  );
}

export function KnowledgeBasePage({ id }: { readonly id: string }) {
  return (
    <AdminScreen current="knowledgeBases">
      {isUuidShape(id) ? <Content id={id} /> : <KnowledgeBaseNotFound />}
    </AdminScreen>
  );
}
