"use client";

// 짝(평가 세트와 지식베이스) 하나의 화면(`/evaluations/pairs/{setId}/{knowledgeBaseId}`, eval-screen 명세 "화면", 티켓 16).
// 평가 세트의 이름과 질의 수, 지식베이스의 이름은 세트를 읽어 얻는다. 기준 바꾸기, 취소, 삭제는 확인한 뒤에 보내고 짝과 실행을
// 다시 읽는다. 비교로 고른 실행은 UUID 로 기억해, 다시 읽어 줄이 바뀌어도 고른 것이 남는다. 그래프에서 고른 지표는 주소의
// `metric` 에 적어, 새로 고치거나 주소를 건네도 같은 지표가 보인다(티켓 21).

import Link from "next/link";
import { useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import { cancelEvaluation, type RunRow } from "../../api/evaluations/runs";
import { isActiveRun } from "../../format/evaluationRuns";
import { type TrendMetric, trendMetricOf } from "../../format/evaluationTrend";
import { retentionSentence, runTime } from "../../format/evaluationPairs";
import { isUuidShape } from "../../format/groups";
import { useEvaluationAction, useEvaluationSet } from "../../hooks/queries/evaluations";
import {
  usePairDetail,
  usePairRuns,
  useRetentionDays,
} from "../../hooks/queries/evaluations/pairs";
import { useBaselineSetting } from "../../hooks/queries/evaluations/results";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { EvaluationBaselineDialog } from "../organisms/EvaluationBaselineDialog";
import { EvaluationCancelDialog } from "../organisms/EvaluationCancelDialog";
import { EvaluationPairView } from "../organisms/EvaluationPairView";
import { AdminScreen } from "./AdminScreen";
import { EvaluationRunRemove } from "./EvaluationRunRemove";
import { EvaluationStart, type StartPreset } from "./EvaluationStart";

/** 지금 열려 있는 창. */
type Overlay =
  | { readonly kind: "start"; readonly preset: StartPreset }
  | { readonly kind: "cancel"; readonly runId: string }
  | { readonly kind: "delete"; readonly run: RunRow };

function NotFound() {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-title">평가 짝을 찾을 수 없습니다</h1>
      <p className="text-body text-text-muted">
        평가 세트나 지식베이스가 삭제됐거나 주소가 잘못됐습니다.
      </p>
      <Link href="/evaluations" className="text-body text-accent hover:text-text">
        검색 평가로
      </Link>
    </div>
  );
}

const MISSING = new Set(["evaluation_set_not_found", "knowledge_base_not_found"]);

function isMissing(failure: { readonly error: unknown } | null): boolean {
  const error = failure?.error;
  return error instanceof RequestFailure && MISSING.has(error.problem?.code ?? "");
}

function Content({
  setId,
  knowledgeBaseId,
}: {
  readonly setId: string;
  readonly knowledgeBaseId: string;
}) {
  const set = useEvaluationSet(setId);
  const pair = usePairDetail(setId, knowledgeBaseId);
  const runs = usePairRuns(setId, knowledgeBaseId);
  const retentionDays = useRetentionDays();
  const reread = (): void => {
    pair.refresh();
    runs.refresh();
  };
  const baseline = useBaselineSetting(reread, reread);
  const action = useEvaluationAction();
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const [selected, setSelected] = useState<readonly RunRow[]>([]);
  const [metric, setMetric] = useState<TrendMetric>(() =>
    trendMetricOf(new URL(location.href).searchParams.get("metric")),
  );
  const chooseMetric = (next: TrendMetric): void => {
    const url = new URL(location.href);
    if (next === "hit_at_5") {
      url.searchParams.delete("metric");
    } else {
      url.searchParams.set("metric", next);
    }
    history.replaceState(history.state, "", url);
    setMetric(next);
  };
  const close = (): void => {
    setOverlay(null);
  };

  if (isMissing(set.failure) || isMissing(pair.failure)) {
    return <NotFound />;
  }
  const base = set.data?.knowledge_bases.find((line) => line.id === knowledgeBaseId);
  if (set.data === undefined || pair.data === undefined || base === undefined) {
    const failure = set.failure ?? pair.failure;
    if (failure !== null) {
      const { message, requestId } = describeFailure(failure.error);
      return (
        <FailureAlert title="평가 짝을 읽지 못했습니다" message={message} requestId={requestId} />
      );
    }
    return <p className="text-body text-text-muted">평가 짝을 읽는 중입니다.</p>;
  }

  const rows = runs.data?.rows ?? null;
  // 지워진 실행과 다시 돌기 시작한 실행은 고른 것에서 뺀다. 새 실행에 밀려 읽은 줄 밖으로 나간 실행(읽은 마지막 줄보다
  // 먼저 요청했고 더 읽을 줄이 있다)은 고른 채로 둔다. 읽은 줄의 범위 안인데 없으면 지워진 것이다.
  const oldest = rows?.at(-1);
  const chosen = selected.flatMap((picked) => {
    const found = rows?.find((run) => run.id === picked.id);
    if (found !== undefined) {
      return found.status === "completed" ? [found] : [];
    }
    const pushedOut =
      runs.data?.hasMore === true &&
      oldest !== undefined &&
      picked.requested_at < oldest.requested_at;
    return pushedOut ? [picked] : [];
  });
  // 알림의 "읽은 때"는 실패한 그 읽기의 것이어야 한다.
  const failed = [set, pair, runs].find((read) => read.failure !== null);
  const cancelTarget =
    overlay?.kind === "cancel"
      ? pair.data.active_runs.find((run) => run.id === overlay.runId)
      : undefined;

  const cancel = (run: RunRow): void => {
    if (action.pending) {
      return;
    }
    void action
      .run(() => cancelEvaluation(run.id))
      .then((result) => {
        reread();
        if ("value" in result) {
          setOverlay((current) => (current?.kind === "cancel" ? null : current));
        }
      });
  };
  const setBaseline = (run: RunRow): void => {
    baseline.choose({
      runId: run.id,
      setId,
      knowledgeBaseId,
      startedAt: runTime(run),
    });
  };

  return (
    <>
      {failed === undefined || failed.failure === null ? null : (
        <ReadFailureAlert
          since={failed.failure.since}
          readAt={failed.readAt}
          error={failed.failure.error}
        />
      )}
      {baseline.failure === null || baseline.question !== null ? null : (
        <FailureAlert
          title="기준 실행을 정하지 못했습니다"
          {...describeFailure(baseline.failure)}
        />
      )}
      <EvaluationPairView
        setId={setId}
        setName={set.data.name}
        knowledgeBaseName={base.name}
        queryCount={set.data.query_count}
        baseline={pair.data.baseline}
        active={pair.data.active_runs.filter((run) => isActiveRun(run.status))}
        baselinePending={baseline.pending}
        onStart={() => {
          setOverlay({ kind: "start", preset: { setId, knowledgeBaseId } });
        }}
        onCancel={(run) => {
          action.reset();
          setOverlay({ kind: "cancel", runId: run.id });
        }}
        trend={{ runs: pair.data.recent_runs, metric, onMetric: chooseMetric }}
        runs={{
          rows,
          reading: runs.failure === null,
          hasMore: runs.data?.hasMore ?? false,
          loadingMore: runs.loadingMore,
          moreFailure: runs.moreFailure,
          onMore: runs.loadMore,
          selected: chosen,
          onToggle: (run) => {
            setSelected(
              chosen.some((picked) => picked.id === run.id)
                ? chosen.filter((picked) => picked.id !== run.id)
                : [...chosen, run],
            );
          },
          retention: retentionDays === null ? null : retentionSentence(retentionDays),
          onSetBaseline: setBaseline,
          onRestart: (run) => {
            setOverlay({
              kind: "start",
              preset: { setId, knowledgeBaseId, rerank: run.rerank },
            });
          },
          onDelete: (run) => {
            setOverlay({ kind: "delete", run });
          },
        }}
      />
      {cancelTarget === undefined ? null : (
        <EvaluationCancelDialog
          measured={cancelTarget.progress.measured}
          total={cancelTarget.progress.total}
          pending={action.pending}
          failure={action.failure}
          onConfirm={() => {
            cancel(cancelTarget);
          }}
          onClose={close}
        />
      )}
      {overlay?.kind === "start" ? (
        <EvaluationStart preset={overlay.preset} onClose={close} />
      ) : null}
      {overlay?.kind === "delete" ? (
        <EvaluationRunRemove
          run={rows?.find((run) => run.id === overlay.run.id) ?? overlay.run}
          onDeleted={() => {
            reread();
            close();
          }}
          onFailed={reread}
          onClose={close}
        />
      ) : null}
      {baseline.question === null ? null : (
        <EvaluationBaselineDialog
          from={baseline.question.from}
          to={baseline.question.startedAt}
          pending={baseline.pending}
          failure={baseline.failure}
          onConfirm={baseline.confirm}
          onClose={baseline.dismiss}
        />
      )}
    </>
  );
}

export function EvaluationPairPage(props: {
  readonly setId: string;
  readonly knowledgeBaseId: string;
}) {
  // 서버는 식별자를 소문자로 낸다. 주소에 대문자로 적혀 있어도 응답의 값과 같은 것으로 견준다.
  const setId = props.setId.toLowerCase();
  const knowledgeBaseId = props.knowledgeBaseId.toLowerCase();
  return (
    <AdminScreen current="evaluations">
      {isUuidShape(setId) && isUuidShape(knowledgeBaseId) ? (
        <Content
          key={`${setId}/${knowledgeBaseId}`}
          setId={setId}
          knowledgeBaseId={knowledgeBaseId}
        />
      ) : (
        <NotFound />
      )}
    </AdminScreen>
  );
}
