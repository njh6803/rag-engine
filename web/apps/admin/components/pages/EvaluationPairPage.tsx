"use client";

// 짝(평가 세트와 지식베이스) 하나의 화면(`/evaluations/pairs/{setId}/{knowledgeBaseId}`, eval-screen 명세 "화면", 티켓 16).
// 짝(평가 세트와 지식베이스) 하나의 화면(`/evaluations/pairs/{setId}/{knowledgeBaseId}`, eval-screen 명세 "화면", 티켓 16).
// 평가 세트의 이름과 질의 수, 지식베이스의 이름은 세트를 읽어 얻는다. 기준 바꾸기, 취소, 삭제, 일정은 확인한 뒤에 보내고 짝과
// 실행과 "확인 필요"를 다시 읽는다. 떨어짐의 알림은 "확인 필요"의 항목에서 온다. 비교로 고른 실행은 UUID 로 기억해, 다시 읽어
// 줄이 바뀌어도 고른 것이 남는다. 그래프에서 고른 지표는 주소의 `metric` 에 적어, 새로 고치거나 주소를 건네도 같은 지표가
// 보인다(티켓 21).

import Link from "next/link";
import { useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import { cancelEvaluation, type RunRow } from "../../api/evaluations/runs";
import { type EvaluationSchedule, updateEvaluationSchedule } from "../../api/evaluations/schedules";
import { isActiveRun } from "../../format/evaluationRuns";
import { type TrendMetric, trendMetricOf } from "../../format/evaluationTrend";
import { retentionSentence, runTime } from "../../format/evaluationPairs";
import { dropAlert } from "../../format/evaluationSchedules";
import { isUuidShape } from "../../format/groups";
import { useEvaluationAction, useEvaluationSet } from "../../hooks/queries/evaluations";
import { useEvaluationAttention } from "../../hooks/queries/evaluations/attention";
import { usePairDetail, usePairOptions, usePairRuns } from "../../hooks/queries/evaluations/pairs";
import { useBaselineSetting } from "../../hooks/queries/evaluations/results";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { EvaluationBaselineDialog } from "../organisms/EvaluationBaselineDialog";
import { EvaluationCancelDialog } from "../organisms/EvaluationCancelDialog";
import { EvaluationPairView } from "../organisms/EvaluationPairView";
import { AdminScreen } from "./AdminScreen";
import { EvaluationRunRemove } from "./EvaluationRunRemove";
import { EvaluationScheduleActions } from "./EvaluationScheduleActions";
import { EvaluationStart, type StartPreset } from "./EvaluationStart";

/** 지금 열려 있는 창. */
type Overlay =
  | { readonly kind: "start"; readonly preset: StartPreset }
  | { readonly kind: "cancel"; readonly runId: string }
  | { readonly kind: "delete"; readonly run: RunRow }
  /** 창을 연 때의 일정. 만드는 창이면 null 이다. */
  | { readonly kind: "schedule"; readonly schedule: EvaluationSchedule | null };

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
  const options = usePairOptions();
  const attention = useEvaluationAttention();
  const reread = (): void => {
    pair.refresh();
    runs.refresh();
    attention.refresh();
  };
  const baseline = useBaselineSetting(reread, reread);
  const action = useEvaluationAction();
  const toggle = useEvaluationAction();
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
  const failed = [set, pair, runs, attention, options].find((read) => read.failure !== null);
  const schedule = pair.data.schedule;
  const dropped = attention.data?.find(
    (item) =>
      item.kind === "drop" &&
      item.evaluation_set_id === setId &&
      item.knowledge_base_id === knowledgeBaseId,
  );
  const alert =
    dropped === undefined
      ? null
      : dropAlert(dropped, { run: rows?.find((run) => run.id === dropped.run_id), schedule });
  // 켜진 일정의 가장 최근 끝난 회차가 기준 실행과 함께 든 질의가 없으면 서버가 떨어짐을 가리지 않는다. 화면의 조건은 서버의
  // 규칙을 어림한 것이다. 서버는 일정을 마지막으로 켠 때와 기준을 정한 때 뒤에 끝난 회차만 보는데 화면은 두 때를 받지 않아,
  // 기준 실행이 끝난 때보다 뒤의 회차인지만 가린다. 그래서 서버가 보지 않는 회차를 두고 안내할 수 있다.
  const scheduled =
    schedule?.enabled === true
      ? rows?.find((run) => run.status === "completed" && run.started_by.kind === "schedule")
      : undefined;
  const reference = pair.data.baseline;
  const incomparable =
    reference !== null &&
    scheduled?.baseline_comparison?.common_query_count === 0 &&
    (scheduled.finished_at ?? "") > (reference.finished_at ?? "");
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
        drop={
          alert === null || dropped === undefined || dropped.drop === null
            ? null
            : { ...alert, runId: dropped.run_id, baselineRunId: dropped.drop.baseline_run_id }
        }
        schedule={schedule}
        incomparable={incomparable}
        toggling={toggle.pending}
        toggleFailure={toggle.failure}
        onToggleSchedule={(enabled) => {
          if (toggle.pending || schedule === null) {
            return;
          }
          void toggle
            .run(() => updateEvaluationSchedule(schedule.id, { enabled }))
            .then(() => {
              reread();
            });
        }}
        onCreateSchedule={() => {
          toggle.reset();
          setOverlay({ kind: "schedule", schedule: null });
        }}
        onEditSchedule={() => {
          toggle.reset();
          setOverlay({ kind: "schedule", schedule });
        }}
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
          retention:
            options.data === undefined
              ? null
              : retentionSentence(options.data.retention_days, schedule),
          droppedRunId: dropped?.run_id ?? null,
          onSetBaseline: setBaseline,
          onRestart: (run) => {
            setOverlay({
              kind: "start",
              preset: { setId, knowledgeBaseId, rerank: run.rerank, judge: run.judge },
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
      {overlay?.kind === "schedule" ? (
        <EvaluationScheduleActions
          setId={setId}
          setName={set.data.name}
          queryCount={set.data.query_count}
          knowledgeBaseId={knowledgeBaseId}
          knowledgeBaseName={base.name}
          schedule={overlay.schedule}
          baseline={pair.data.baseline}
          rerankerInstalled={options.data?.reranker_installed ?? null}
          rerankerEnabled={base.reranker_enabled}
          judgeConfigured={options.data?.judge_configured ?? null}
          optionsFailure={options.failure}
          onChanged={reread}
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
    <AdminScreen current="evaluations" attention="watch">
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
