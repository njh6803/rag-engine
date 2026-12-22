"use client";

// 원천 목록 화면(`/sources`, admin 명세 "화면", 그려 둔 보드 src-list). 서버가 아는 원천을 모두 읽어 표로 보이고, 도는 동기화나
// 지우거나 복구하거나 옮기는 작업이 있으면 5초마다 다시 읽는다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다. 지운 원천의 복구는
// 목록에서 바로 누른다. 머리의 "원천 만들기"는 만드는 화면(`/new-source`)으로 옮겨 가는 링크다.

import { useState } from "react";
import { describeFailure } from "../../api/failure";
import { sourceRequests, useSourceAction, useSources } from "../../hooks/queries/sources";
import { type SourceFilter } from "../../format/sources";
import { FailureAlert } from "../molecules/FailureAlert";
import { LinkButton } from "../molecules/LinkButton";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { SourcesView } from "../organisms/SourcesView";
import { AdminScreen } from "./AdminScreen";

const NO_FILTER: SourceFilter = { name: "", kind: "all", status: "all", showDeleted: false };

function Content() {
  const sources = useSources();
  const action = useSourceAction();
  const [filter, setFilter] = useState<SourceFilter>(NO_FILTER);
  const failure = action.failure === null ? null : describeFailure(action.failure);

  return (
    <>
      <ScreenHeader
        title="원천"
        description="문서를 가져오는 곳입니다. 서버 폴더는 정해 둔 일정에 서버가 읽어 오고, 수집 API와 파일 올리기는 다른 시스템이나 사람이 보내 줍니다."
        action={
          <LinkButton href="/new-source" variant="primary">
            원천 만들기
          </LinkButton>
        }
      />
      {sources.failure === null ? null : (
        <ReadFailureAlert
          since={sources.failure.since}
          readAt={sources.readAt}
          error={sources.failure.error}
        />
      )}
      {failure === null ? null : (
        <FailureAlert
          title="원천을 복구하지 못했습니다"
          message={failure.message}
          requestId={failure.requestId}
        />
      )}
      <SourcesView
        sources={sources.data ?? null}
        reading={sources.failure === null}
        filter={filter}
        onFilter={setFilter}
        now={sources.readAt ?? new Date()}
        restoring={action.pending}
        onRestore={(name) => {
          void action.run(sourceRequests(name).restore).then(() => {
            sources.refresh();
          });
        }}
      />
    </>
  );
}

export function SourcesPage() {
  return (
    <AdminScreen current="sources">
      <Content />
    </AdminScreen>
  );
}
