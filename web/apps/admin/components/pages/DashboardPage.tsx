"use client";

// 대시보드(`/`, admin 명세 "화면", 그려 둔 보드 dash, dash-empty, dash-error, dash-m). 문서와 조각의 수, 수집 대기와 실패, 원천마다
// 마지막 동기화, 현재 색인 버전, 최근 24시간의 검색 지연을 한 화면에 보인다. 집계와 원천 목록과 지식베이스 목록을 따로 읽고 모두
// 30초마다 다시 읽는다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보이고, "새로 고침" 은 셋을 바로 다시 읽는다. 집계에는 평가의
// "확인 필요"도 실려 와서, 틀은 목록을 따로 읽지 않고 이 화면이 알려 준 것으로 메뉴의 세모를 정한다.

import { Button } from "@rag-engine/ui";
import { memo, useEffect } from "react";
import {
  useDashboardKnowledgeBases,
  useDashboardSources,
  useDashboardTotals,
  useReindexAction,
  useReingestFailedAction,
} from "../../hooks/queries/dashboard";
import { useAttentionReport } from "../../hooks/queries/evaluations/attention";
import { clockOf } from "../../hooks/usePolledRead";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { DashboardView } from "../organisms/DashboardView";
import { AdminScreen } from "./AdminScreen";

// 함수를 `AdminScreen` 에 넘기면 본문이 계정 쪽의 그리기마다 다시 그려진다. 감싸지 않았을 때 "돌고 있는 동기화가 있어도 5초에는
// 읽지 않고 30초마다 읽는다" 시험이 실패했고 감싸면 통과했다(손으로 돌려 봤고 원인은 재지 않았다). 계정의 단계가 같으면
// 다시 그리지 않도록 `memo` 로 감싼다.
const Content = memo(function Content({
  canManageBackups,
}: {
  readonly canManageBackups: boolean;
}) {
  const totals = useDashboardTotals();
  const sources = useDashboardSources();
  const knowledgeBases = useDashboardKnowledgeBases();
  const reindex = useReindexAction(knowledgeBases.refresh, knowledgeBases.data?.knowledgeBases);
  const reingest = useReingestFailedAction(totals.refresh, totals.data);
  const reads = [totals, sources, knowledgeBases];
  // 실패가 하나라도 있으면 알림을 하나만 보인다. 가장 먼저 시작된 실패를 알린다.
  const failing = reads
    .flatMap((read) => (read.failure === null ? [] : [{ read, failure: read.failure }]))
    .sort((a, b) => a.failure.since.getTime() - b.failure.since.getTime())
    .at(0);
  const readAt = totals.readAt;
  const reportAttention = useAttentionReport();
  const flagged =
    totals.data === undefined ? undefined : totals.data.evaluation_attention.length > 0;
  useEffect(() => {
    if (flagged !== undefined) {
      reportAttention(flagged);
    }
  }, [flagged, reportAttention]);

  return (
    <>
      <ScreenHeader
        title="대시보드"
        description={
          readAt === null
            ? "30초마다 새로 읽습니다."
            : `30초마다 새로 읽습니다. ${clockOf(readAt)}에 읽었습니다.`
        }
        action={
          <Button
            variant="secondary"
            onClick={() => {
              for (const read of reads) {
                read.refresh();
              }
            }}
          >
            새로 고침
          </Button>
        }
      />
      {failing === undefined ? null : (
        <ReadFailureAlert
          since={failing.failure.since}
          readAt={failing.read.readAt}
          error={failing.failure.error}
        />
      )}
      <DashboardView
        dashboard={totals.data ?? null}
        sources={sources.data ?? null}
        knowledgeBases={knowledgeBases.data?.knowledgeBases ?? null}
        installation={knowledgeBases.data?.installation ?? null}
        reading={failing === undefined}
        now={sources.readAt ?? new Date()}
        canManageBackups={canManageBackups}
        reindex={{ pending: reindex.pending, failure: reindex.failure, onStart: reindex.start }}
        reingest={{
          pending: reingest.pending,
          failure: reingest.failure,
          result: reingest.result,
          onReingest: reingest.start,
        }}
      />
    </>
  );
});

export function DashboardPage() {
  return (
    <AdminScreen current="dashboard" attention="reported">
      {(me) => <Content canManageBackups={me.tier === "system_admin"} />}
    </AdminScreen>
  );
}
