"use client";

// 대시보드(`/`, admin 명세 "화면", 그려 둔 보드 dash, dash-empty, dash-error, dash-m). 문서와 조각의 수, 수집 대기와 실패, 원천마다
// 마지막 동기화, 현재 색인 버전, 최근 24시간의 검색 지연을 한 화면에 보인다. 집계와 원천 목록과 지식베이스 목록을 따로 읽고 모두
// 30초마다 다시 읽는다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보이고, "새로 고침" 은 셋을 바로 다시 읽는다.

import { Button } from "@rag-engine/ui";
import {
  useDashboardKnowledgeBases,
  useDashboardSources,
  useDashboardTotals,
  useReindexAction,
} from "../../hooks/queries/dashboard";
import { clockOf } from "../../hooks/usePolledRead";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { DashboardView } from "../organisms/DashboardView";
import { AdminScreen } from "./AdminScreen";

function Content() {
  const totals = useDashboardTotals();
  const sources = useDashboardSources();
  const knowledgeBases = useDashboardKnowledgeBases();
  const reindex = useReindexAction(knowledgeBases.refresh, knowledgeBases.data);
  const reads = [totals, sources, knowledgeBases];
  // 실패가 하나라도 있으면 알림을 하나만 보인다. 가장 먼저 시작된 실패를 알린다.
  const failing = reads
    .flatMap((read) => (read.failure === null ? [] : [{ read, failure: read.failure }]))
    .sort((a, b) => a.failure.since.getTime() - b.failure.since.getTime())
    .at(0);
  const readAt = totals.readAt;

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
        knowledgeBases={knowledgeBases.data ?? null}
        reading={failing === undefined}
        now={sources.readAt ?? new Date()}
        reindex={{ pending: reindex.pending, failure: reindex.failure, onStart: reindex.start }}
      />
    </>
  );
}

export function DashboardPage() {
  return (
    <AdminScreen current="dashboard">
      <Content />
    </AdminScreen>
  );
}
