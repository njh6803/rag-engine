"use client";

// 검색 시험 화면(`/search`, admin 명세 "검색 시험", 그려 둔 보드 try, try-states, try-m). 질문을 넣고 지식베이스를 고르면 MCP 검색 도구가
// 같은 질문에 내는 것과 같은 결과가 점수, 근거 위치, 걸린 시간과 함께 뜬다. 결과 수, 최소 점수, 갱신일 범위를 바꿔 본다. 질문은
// 화면 안의 상태로만 두고 주소, 브라우저 저장소, SWR 의 키와 캐시에 올리지 않는다(원칙 V, 명세 "검색 시험").
//
// 고른 지식베이스의 현재 색인 버전이 없는지는 지식베이스 목록의 응답으로 가른다. 서버는 그때 검색에 빈 결과를 내서 "결과 없음"과 가를 수
// 없기 때문이다. 목록은 30초마다 다시 읽는다. 처음 읽지 못하면 알리고 검색 단추를 잠근다. 다시 읽다가 실패하면 마지막으로 읽은 목록을
// 그대로 쓰고 위에 알림만 선다.

import { type ReactNode, useState } from "react";
import { describeFailure } from "../../api/failure";
import { causeOf } from "../../api/search";
import {
  bodyOf,
  EMPTY_DRAFT,
  groupsWithin,
  issuesOfFailure,
  type SearchDraft,
  type SearchIssues,
} from "../../format/search";
import { useSearchKnowledgeBases, useSearchRun } from "../../hooks/queries/search";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { SearchFailureNotice } from "../molecules/SearchFailureNotice";
import { SearchTestView } from "../organisms/SearchTestView";
import { AdminScreen } from "./AdminScreen";

function Content() {
  const knowledgeBases = useSearchKnowledgeBases();
  const search = useSearchRun();
  const [draft, setDraft] = useState<SearchDraft>(EMPTY_DRAFT);
  // 화면이 요청을 보내기 전에 막은 칸의 까닭. 칸을 고치면 걷는다.
  const [issues, setIssues] = useState<SearchIssues>({});
  // 마지막 검색을 보낸 뒤 칸을 고쳤는지. 고쳤으면 서버가 그 검색에서 거절한 까닭은 칸 아래에서 걷는다.
  const [edited, setEdited] = useState(false);
  // 마지막 검색을 보낸 지식베이스의 이름. 검색 뒤에 지식베이스를 바꿔도 알림은 검색한 곳을 말한다.
  const [askedName, setAskedName] = useState("");

  const known = knowledgeBases.data ?? [];
  // 아직 고르지 않았으면 기본 지식베이스(`is_default`), 없으면 목록의 첫 지식베이스다. 이름이 "default" 인지로 가르지 않는다.
  // 이름은 바뀔 수 있고 지식베이스는 UUID 로 가리킨다.
  const chosen =
    draft.knowledgeBase !== ""
      ? draft.knowledgeBase
      : (known.find((item) => item.is_default)?.id ?? known[0]?.id ?? "");
  const selected = known.find((item) => item.id === chosen);
  // 고른 그룹 가운데 고른 지식베이스에 아직 든 것만 거르기로 쓴다. 목록을 다시 읽다가 그룹이 빠졌을 때 낡은 값이 요청에 남지 않게 한다.
  const effective: SearchDraft = {
    ...draft,
    knowledgeBase: chosen,
    groups: groupsWithin(draft.groups, selected),
  };
  const noCurrentVersion = selected !== undefined && selected.current_index_version === null;

  const submit = (): void => {
    const built = bodyOf(effective);
    if ("issues" in built) {
      setIssues(built.issues);
      return;
    }
    setIssues({});
    setEdited(false);
    setAskedName(selected?.name ?? "");
    void search.run(built.body).then(() => undefined);
  };

  const failure = search.failure === null ? null : describeFailure(search.failure);
  const fromServer: SearchIssues = search.failure === null ? {} : issuesOfFailure(search.failure);
  const shownIssues: SearchIssues = { ...(edited ? {} : fromServer), ...issues };
  // 칸을 가리지 못한 실패(서버가 못 했다, 닿지 못했다)는 결과 자리의 알림이다. 칸을 가리킨 422 는 그 칸 아래에 선다.
  const fieldRejected = search.failure !== null && search.failure.issues.length > 0;
  let notice: ReactNode = null;
  if (failure !== null && !(fieldRejected && fromServer.rest === undefined)) {
    const cause = causeOf(search.failure);
    notice =
      cause === null ? (
        <FailureAlert
          title="검색하지 못했습니다"
          message={fromServer.rest ?? failure.message}
          requestId={failure.requestId}
        />
      ) : (
        <SearchFailureNotice
          cause={cause}
          knowledgeBaseName={askedName}
          requestId={failure.requestId}
        />
      );
  } else if (issues.rest !== undefined) {
    // 화면이 막은 것 가운데 칸 아래에 둘 수 없는 것. 지식베이스가 하나도 없어 고를 것이 없을 때다.
    notice = <FailureAlert title="검색할 수 없습니다" message={issues.rest} requestId={null} />;
  }

  return (
    <>
      <ScreenHeader
        title="검색 시험"
        description="MCP 클라이언트가 같은 질문으로 검색하면 받는 결과입니다."
      />
      {knowledgeBases.failure === null ? null : (
        <ReadFailureAlert
          since={knowledgeBases.failure.since}
          readAt={knowledgeBases.readAt}
          error={knowledgeBases.failure.error}
        />
      )}
      <SearchTestView
        draft={effective}
        onChange={(next) => {
          setDraft(next);
          setIssues({});
          setEdited(true);
        }}
        knowledgeBases={known}
        noCurrentVersion={noCurrentVersion}
        issues={shownIssues}
        pending={search.pending}
        unreadable={knowledgeBases.data === undefined}
        response={search.response}
        failure={notice}
        onSubmit={submit}
      />
    </>
  );
}

export function SearchTestPage() {
  return (
    <AdminScreen current="search">
      <Content />
    </AdminScreen>
  );
}
