"use client";

// 평가 실행 하나의 화면(`/evaluations/runs/{id}`, eval-screen 명세 "화면", 티켓 13). 대기 중이거나 도는 평가는 5초마다, 아니면
// 30초마다 읽는다(판정이 대기 중이거나 도는 동안도 5초다). 평가의 취소는 확인한 뒤에 보내고 "판정 취소"는 바로 보낸다. 둘 다
// 응답의 실행으로 바로 바꾼다. LLM 판정은 확인 창을 거쳐야만 건다. 끝난 평가의 탭과 거르기는 주소의 질의 인자에 실어, 새로 고치거나 주소를 건네도 같은 화면이 나온다.
// 기준 실행으로 정하기는 기준이 이미 있으면 되묻는다.

import Link from "next/link";
import { useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import { goTo } from "../../api/session";
import {
  cancelEvaluation,
  cancelEvaluationJudgment,
  type EvaluationCandidate,
  type EvaluationRun,
  type RunQueryFilter,
  startEvaluationJudgment,
} from "../../api/evaluations/runs";
import { canJudge, isActiveJudgment } from "../../format/evaluationJudgments";
import { countedQueries, finalStage, STAGE_LABEL } from "../../format/evaluationResults";
import { isActiveRun } from "../../format/evaluationRuns";
import {
  resultAddress,
  resultParams,
  type ResultTab,
  runQueryFilterOf,
} from "../../format/evaluationResultAddress";
import { pairHref } from "../../format/evaluationPairs";
import { isUuidShape } from "../../format/groups";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import { useAttentionRefresh } from "../../hooks/queries/evaluations/attention";
import { useJudgeSettings } from "../../hooks/queries/evaluations/judgment";
import {
  useBaselineSetting,
  useCandidates,
  useRunQueries,
} from "../../hooks/queries/evaluations/results";
import { useEvaluationRun } from "../../hooks/queries/evaluations/runs";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { EvaluationBaselineDialog } from "../organisms/EvaluationBaselineDialog";
import { EvaluationCancelDialog } from "../organisms/EvaluationCancelDialog";
import { EvaluationJudgeDialog } from "../organisms/EvaluationJudgeDialog";
import { EvaluationRunView } from "../organisms/EvaluationRunView";
import { AdminScreen } from "./AdminScreen";
import { EvaluationCandidateAdd } from "./EvaluationCandidateAdd";
import { EvaluationRunRemove } from "./EvaluationRunRemove";
import { EvaluationStart } from "./EvaluationStart";

/** 지금 열려 있는 창. */
type Overlay = "cancel" | "restart" | "delete" | "judge" | null;

function NotFound() {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-title">평가 실행을 찾을 수 없습니다</h1>
      <p className="text-body text-text-muted">삭제됐거나 주소가 잘못됐습니다.</p>
      <Link href="/evaluations" className="text-body text-accent hover:text-text">
        검색 평가로
      </Link>
    </div>
  );
}

function presetOf(run: EvaluationRun) {
  return {
    setId: run.evaluation_set_id,
    knowledgeBaseId: run.knowledge_base_id,
    rerank: run.rerank,
    judge: run.judge,
  };
}

function Content({ id }: { readonly id: string }) {
  const read = useEvaluationRun(id);
  const action = useEvaluationAction();
  // 기준을 새로 정하면 떨어짐의 표시가 없어지므로 메뉴의 세모도 다시 읽는다.
  const refreshAttention = useAttentionRefresh();
  const baseline = useBaselineSetting((run) => {
    read.set(run);
    refreshAttention();
  }, read.refresh);
  const [shown, setShown] = useState(() => resultAddress(new URL(location.href)));
  const completed = read.data?.status === "completed";
  const queries = useRunQueries(id, completed ? runQueryFilterOf(shown) : null);
  const judged = completed && read.data.judgment.status === "completed";
  const candidates = useCandidates(id, judged && shown.tab === "candidates" ? shown.filter : null);
  // 추가하는 창이 든 후보.
  const [adding, setAdding] = useState<EvaluationCandidate | null>(null);
  // 판정을 걸 수 있는 실행에서만 허용을 읽는다.
  const judge = useJudgeSettings(
    read.data !== undefined && canJudge(read.data) ? read.data.knowledge_base_id : null,
  );
  const judging = useEvaluationAction();
  const judgeCancel = useEvaluationAction();
  const [overlay, setOverlay] = useState<Overlay>(null);
  const close = (): void => {
    setOverlay(null);
  };

  const error = read.failure?.error;
  if (error instanceof RequestFailure && error.problem?.code === "evaluation_run_not_found") {
    return <NotFound />;
  }
  const run = read.data;
  if (run === undefined) {
    if (read.failure !== null) {
      const { message, requestId } = describeFailure(read.failure.error);
      return (
        <FailureAlert title="평가 실행을 읽지 못했습니다" message={message} requestId={requestId} />
      );
    }
    return <p className="text-body text-text-muted">평가 실행을 읽는 중입니다.</p>;
  }

  // 확인 창을 연 사이 다른 곳에서 건 판정이 돌거나 끝난 것이 읽히면 창을 치운다. 숨기기만 하면 그 판정이 끝난 뒤에 누르지
  // 않은 창이 다시 선다.
  if (overlay === "judge" && !canJudge(run)) {
    setOverlay(null);
  }
  // 끝난 판정의 취소 실패는 잊는다. 남겨 두면 다음 판정에 앞의 알림이 다시 뜬다.
  if (judgeCancel.failure !== null && !isActiveJudgment(run.judgment.status)) {
    judgeCancel.reset();
  }

  const show = (tab: ResultTab, filter: RunQueryFilter): void => {
    const url = new URL(location.href);
    resultParams(url.searchParams, { tab, filter });
    history.replaceState(history.state, "", url);
    setShown({ tab, filter });
  };
  const setBaseline = (): void => {
    baseline.choose({
      runId: run.id,
      setId: run.evaluation_set_id,
      knowledgeBaseId: run.knowledge_base_id,
      startedAt: run.started_at ?? run.requested_at,
    });
  };

  const cancel = (): void => {
    if (action.pending) {
      return;
    }
    void action
      .run(() => cancelEvaluation(run.id))
      .then((result) => {
        if ("value" in result) {
          read.set(result.value);
          // 응답이 늦으면 그사이 읽기가 확인 창을 내리고 사람이 다시 시작 창을 열었을 수 있다. 취소 창만 닫는다.
          setOverlay((current) => (current === "cancel" ? null : current));
          return;
        }
        // 거절됐거나 닿지 못했다. 까닭은 창에 두고 지금의 상태를 다시 읽는다. 그사이 끝난 평가면 창이 내려간다.
        read.refresh();
      });
  };

  const startJudgment = (): void => {
    if (judging.pending) {
      return;
    }
    void judging
      .run(() => startEvaluationJudgment(run.id))
      .then((result) => {
        if ("value" in result) {
          read.set(result.value);
          setOverlay((current) => (current === "judge" ? null : current));
          return;
        }
        // 거절됐거나 닿지 못했다. 까닭은 창에 두고, 그사이 달라진 허용과 상태를 다시 읽는다.
        read.refresh();
        judge.refresh();
      });
  };
  const cancelJudgment = (): void => {
    if (judgeCancel.pending) {
      return;
    }
    void judgeCancel
      .run(() => cancelEvaluationJudgment(run.id))
      .then((result) => {
        if ("value" in result) {
          read.set(result.value);
          return;
        }
        read.refresh();
      });
  };

  return (
    <>
      {judgeCancel.failure === null ? null : (
        <FailureAlert
          title="판정을 취소하지 못했습니다"
          {...describeFailure(judgeCancel.failure)}
        />
      )}
      {read.failure === null ? null : (
        <ReadFailureAlert
          since={read.failure.since}
          readAt={read.readAt}
          error={read.failure.error}
        />
      )}
      {!completed || queries.failure === null ? null : (
        <ReadFailureAlert
          since={queries.failure.since}
          readAt={queries.readAt}
          error={queries.failure.error}
        />
      )}
      {!judged || candidates.failure === null ? null : (
        <ReadFailureAlert
          since={candidates.failure.since}
          readAt={candidates.readAt}
          error={candidates.failure.error}
        />
      )}
      {baseline.failure === null || baseline.question !== null ? null : (
        <FailureAlert
          title="기준 실행을 정하지 못했습니다"
          {...describeFailure(baseline.failure)}
        />
      )}
      <EvaluationRunView
        onSetBaseline={setBaseline}
        baselinePending={baseline.pending}
        result={{
          tab: shown.tab,
          filter: shown.filter,
          rows: {
            queries: queries.data?.rows ?? null,
            reading: queries.failure === null,
            hasMore: queries.data?.hasMore ?? false,
            loadingMore: queries.loadingMore,
            moreFailure: queries.moreFailure,
            onMore: queries.loadMore,
          },
          candidates: {
            candidates: candidates.data?.rows ?? null,
            reading: candidates.failure === null,
            hasMore: candidates.data?.hasMore ?? false,
            loadingMore: candidates.loadingMore,
            moreFailure: candidates.moreFailure,
            onMore: candidates.loadMore,
            onAdd: setAdding,
          },
          onTab: show,
        }}
        run={run}
        judgment={{
          lock: judge.lock,
          cancelling: judgeCancel.pending,
          onJudge: () => {
            judging.reset();
            setOverlay("judge");
          },
          onCancel: cancelJudgment,
        }}
        now={read.readAt ?? new Date()}
        onDelete={() => {
          setOverlay("delete");
        }}
        onCancel={() => {
          // 앞 취소의 실패가 새 확인 창에 남지 않게 걷는다.
          action.reset();
          setOverlay("cancel");
        }}
        onRestart={() => {
          setOverlay("restart");
        }}
      />
      {overlay === "cancel" && isActiveRun(run.status) ? (
        <EvaluationCancelDialog
          measured={run.progress.measured}
          total={run.progress.total}
          pending={action.pending}
          failure={action.failure}
          onConfirm={cancel}
          onClose={close}
        />
      ) : null}
      {overlay === "restart" ? <EvaluationStart preset={presetOf(run)} onClose={close} /> : null}
      {overlay === "delete" ? (
        <EvaluationRunRemove
          run={run}
          onDeleted={() => {
            goTo(pairHref(run.evaluation_set_id, run.knowledge_base_id));
          }}
          onFailed={read.refresh}
          onClose={close}
        />
      ) : null}
      {overlay === "judge" ? (
        <EvaluationJudgeDialog
          stage={STAGE_LABEL[finalStage(run.rerank)]}
          measuredQueries={countedQueries(run)}
          knowledgeBaseName={run.knowledge_base_name ?? "지식베이스"}
          pending={judging.pending}
          failure={judging.failure}
          onConfirm={startJudgment}
          onClose={close}
        />
      ) : null}
      {adding === null ? null : (
        <EvaluationCandidateAdd
          run={run}
          // 거절된 뒤 다시 읽은 값이 있으면 그것을 보인다. "지금의 기대 근거"가 옛 값으로 남지 않게 한다.
          candidate={candidates.data?.rows.find((row) => row.id === adding.id) ?? adding}
          onAdded={(added) => {
            const shownRows = candidates.data;
            if (shownRows !== undefined) {
              candidates.set({
                ...shownRows,
                rows: shownRows.rows.map((row) => (row.id === added.id ? added : row)),
              });
            }
            // 같은 질의의 다른 후보가 보이는 지금의 기대 근거와, 실행의 "세트가 바뀜" 표시를 새로 읽는다.
            candidates.refresh();
            read.refresh();
            setAdding(null);
          }}
          onFailed={() => {
            candidates.refresh();
            read.refresh();
          }}
          onClose={() => {
            setAdding(null);
          }}
        />
      )}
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

export function EvaluationRunPage({ id }: { readonly id: string }) {
  return (
    <AdminScreen current="evaluations">
      {isUuidShape(id) ? <Content key={id} id={id} /> : <NotFound />}
    </AdminScreen>
  );
}
