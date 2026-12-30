"use client";

// 평가 실행 하나의 화면(`/evaluations/runs/{id}`, eval-screen 명세 "화면", 티켓 13). 대기 중이거나 도는 평가는 5초마다, 아니면
// 30초마다 읽는다. 취소는 확인한 뒤에 보내고, 응답의 실행으로 바로 바꾼다.

import Link from "next/link";
import { useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import { cancelEvaluation, type EvaluationRun } from "../../api/evaluations/runs";
import { isActiveRun } from "../../format/evaluationRuns";
import { isUuidShape } from "../../format/groups";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import { useEvaluationRun } from "../../hooks/queries/evaluations/runs";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { EvaluationCancelDialog } from "../organisms/EvaluationCancelDialog";
import { EvaluationRunView } from "../organisms/EvaluationRunView";
import { AdminScreen } from "./AdminScreen";
import { EvaluationStart } from "./EvaluationStart";

/** 지금 열려 있는 창. */
type Overlay = "cancel" | "restart" | null;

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
  };
}

function Content({ id }: { readonly id: string }) {
  const read = useEvaluationRun(id);
  const action = useEvaluationAction();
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

  return (
    <>
      {read.failure === null ? null : (
        <ReadFailureAlert
          since={read.failure.since}
          readAt={read.readAt}
          error={read.failure.error}
        />
      )}
      <EvaluationRunView
        run={run}
        now={read.readAt ?? new Date()}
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
