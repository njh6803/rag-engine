"use client";

// 끝난 평가의 질의 하나의 화면(`/evaluations/runs/{id}/queries/{queryId}`, eval-screen 명세 "화면", 티켓 15). 조각의 글은 이
// 화면이 읽는다(`get_evaluation_run_query`). 어느 목록에서 왔는지(탭과 거르기)는 주소의 질의 인자에 있어, 앞 질의와 다음
// 질의가 그 목록을 따라가고 새로 고쳐도 같은 질의가 나온다. 주소의 탭이 "놓친 질의"나 "모든 질의"가 아니면 놓친 질의는 "놓친
// 질의", 그 밖에는 "모든 질의"를 따른다. 그 목록은 앞뒤를 알려고 모두 읽는다. 고른 보기는 브라우저가 기억하고, 좁은 화면에서
// "목록 옆"은 단계별로 보인다.

import Link from "next/link";
import { useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import type { RunQueryDetail } from "../../api/evaluations/runs";
import {
  NO_RUN_FILTER,
  resultAddress,
  type ResultAddress,
  runAddress,
  runQueryAddress,
  runQueryFilterOf,
} from "../../format/evaluationResultAddress";
import { isUuidShape } from "../../format/groups";
import { useAllRunQueries, useRunQueryDetail } from "../../hooks/queries/evaluations/results";
import { useEvaluationRun } from "../../hooks/queries/evaluations/runs";
import { useQueryView } from "../../hooks/useQueryView";
import { useWideScreen } from "../../hooks/useWideScreen";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import type { QueryNav } from "../organisms/EvaluationQueryParts";
import { EvaluationQuerySide, type ListedQuery } from "../organisms/EvaluationQuerySide";
import { EvaluationQueryView } from "../organisms/EvaluationQueryView";
import { AdminScreen } from "./AdminScreen";

function Missing({
  title,
  body,
  href,
  link,
}: {
  readonly title: string;
  readonly body: string;
  readonly href: string;
  readonly link: string;
}) {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-title">{title}</h1>
      <p className="text-body text-text-muted">{body}</p>
      <Link href={href} className="text-body text-accent hover:text-text">
        {link}
      </Link>
    </div>
  );
}

function RunNotFound() {
  return (
    <Missing
      title="평가 실행을 찾을 수 없습니다"
      body="삭제됐거나 주소가 잘못됐습니다."
      href="/evaluations"
      link="검색 평가로"
    />
  );
}

function QueryNotFound({ runId }: { readonly runId: string }) {
  return (
    <Missing
      title="평가 결과의 질의를 찾을 수 없습니다"
      body="주소가 잘못됐습니다."
      href={`/evaluations/runs/${runId}`}
      link="평가 결과로"
    />
  );
}

/**
 * 옮겨 다닐 목록. 주소의 탭이 "놓친 질의"나 "모든 질의"면 그것이라 질의를 읽기 전에 정해진다. 아니면 그 질의의 결과로 정하고,
 * 질의를 아직 읽지 못했으면 null 이다.
 */
function listOf(shown: ResultAddress, query: RunQueryDetail | undefined): ResultAddress | null {
  if (shown.tab === "miss" || shown.tab === "all") {
    return shown;
  }
  if (query === undefined) {
    return null;
  }
  return { tab: query.outcome === "missed" ? "miss" : "all", filter: NO_RUN_FILTER };
}

function codeOf(failure: { readonly error: unknown } | null): string | undefined {
  const error = failure?.error;
  return error instanceof RequestFailure ? error.problem?.code : undefined;
}

function Content({ runId, queryId }: { readonly runId: string; readonly queryId: string }) {
  const run = useEvaluationRun(runId);
  const detail = useRunQueryDetail(runId, queryId);
  const [shown] = useState(() => resultAddress(new URL(location.href)));
  const [chosen, choose] = useQueryView();
  const wide = useWideScreen();
  const query = detail.data;
  const address = listOf(shown, query);
  const list = useAllRunQueries(runId, address === null ? null : runQueryFilterOf(address));

  if (codeOf(run.failure) === "evaluation_run_not_found") {
    return <RunNotFound />;
  }
  if (codeOf(detail.failure) === "evaluation_query_not_found") {
    return <QueryNotFound runId={runId} />;
  }
  if (codeOf(detail.failure) === "evaluation_not_completed") {
    return (
      <Missing
        title="끝까지 돈 평가의 질의만 볼 수 있습니다"
        body="이 평가는 아직 끝나지 않았거나 끝까지 돌지 못했습니다."
        href={`/evaluations/runs/${runId}`}
        link="평가로"
      />
    );
  }
  if (run.data === undefined || query === undefined || address === null) {
    const failure = run.failure ?? detail.failure;
    if (failure !== null) {
      const { message, requestId } = describeFailure(failure.error);
      return (
        <FailureAlert title="질의를 읽지 못했습니다" message={message} requestId={requestId} />
      );
    }
    return <p className="text-body text-text-muted">질의를 읽는 중입니다.</p>;
  }

  const rows = list.data ?? null;
  const position = rows === null ? -1 : rows.findIndex((row) => row.id === queryId);
  const hrefAt = (at: number): string | null => {
    const found = position < 0 ? undefined : rows?.[at];
    return found === undefined ? null : runQueryAddress(runId, found.id, address);
  };
  const nav: QueryNav = {
    tab: address.tab === "miss" ? "miss" : "all",
    listHref: runAddress(runId, address),
    position: position < 0 ? null : position,
    total: rows?.length ?? null,
    prevHref: position < 1 ? null : hrefAt(position - 1),
    nextHref: hrefAt(position + 1),
  };
  const view = chosen === "side" && !wide ? "stage" : chosen;
  const listed: readonly ListedQuery[] | null =
    rows?.map((row) => ({ query: row, href: runQueryAddress(runId, row.id, address) })) ?? null;
  const failed = detail.failure ?? run.failure ?? list.failure;

  return (
    <>
      {failed === null ? null : (
        <ReadFailureAlert since={failed.since} readAt={detail.readAt} error={failed.error} />
      )}
      {view === "side" ? (
        <EvaluationQuerySide
          run={run.data}
          query={query}
          nav={nav}
          list={listed}
          view={view}
          onView={choose}
        />
      ) : (
        <EvaluationQueryView
          run={run.data}
          query={query}
          nav={nav}
          view={view}
          wide={wide}
          onView={choose}
        />
      )}
    </>
  );
}

export function EvaluationRunQueryPage({
  runId,
  queryId,
}: {
  readonly runId: string;
  readonly queryId: string;
}) {
  return (
    <AdminScreen current="evaluations">
      {!isUuidShape(runId) ? (
        <RunNotFound />
      ) : isUuidShape(queryId) ? (
        <Content key={`${runId}/${queryId}`} runId={runId} queryId={queryId} />
      ) : (
        <QueryNotFound runId={runId} />
      )}
    </AdminScreen>
  );
}
