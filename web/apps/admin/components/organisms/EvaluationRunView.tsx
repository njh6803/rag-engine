// 평가 실행 하나의 본문(eval-screen 명세 "화면", 그려 둔 보드 going, waiting, canceled, failed). 상태마다 알리는 것과 그 평가의
// 조건을 보인다. 끝까지 돈 평가의 결과는 결과 화면의 티켓이 짓고, 그 전까지는 적중률@5와 MRR만 보인다. 서버 요청은 모르고
// 처리기로 받는다. 판정 줄은 판정의 티켓이 더한다.

import { Alert, Button } from "@rag-engine/ui";
import Link from "next/link";
import { useId, type ReactNode } from "react";
import type { EvaluationRun } from "../../api/evaluations/runs";
import {
  cancelledSentence,
  failureSentences,
  isActiveRun,
  queueAheadText,
  queueSentences,
  startedSentence,
} from "../../format/evaluationRuns";
import { count, elapsed, monthDayTime } from "../../format/time";
import { ProgressTrack } from "../molecules/ProgressTrack";
import { RunBadge } from "../molecules/RunBadge";

const CRUMB = "text-accent hover:text-text";
const BOX = "flex flex-col gap-3 rounded-l border border-border bg-bg-raised p-4";

interface EvaluationRunViewProps {
  readonly run: EvaluationRun;
  /** 지난 시간을 셀 때의 지금. 마지막으로 읽은 때다. */
  readonly now: Date;
  readonly onCancel: () => void;
  readonly onRestart: () => void;
}

function Waiting({ run }: { readonly run: EvaluationRun }) {
  const queue = run.queue;
  if (queue === null) {
    return null;
  }
  const { running, after } = queueSentences(queue);
  const ahead = queueAheadText(queue.waiting_ahead);
  return (
    <div className={BOX}>
      <h2 className="text-body font-semibold">
        {running.length === 0 ? "시작을 기다립니다" : "앞의 평가가 끝나기를 기다립니다"}
      </h2>
      <p className="text-small text-text-muted">작업자마다 평가를 한 번에 하나씩 돌립니다.</p>
      {running.map((line) => (
        <p key={line.runId} className="text-body">
          <Link href={`/evaluations/runs/${line.runId}`} className={`underline ${CRUMB}`}>
            {line.name}
          </Link>
          {line.rest}
        </p>
      ))}
      <p className="text-body">{after}</p>
      {ahead === null ? null : <p className="text-body">{ahead}</p>}
    </div>
  );
}

function Going({ run, now }: { readonly run: EvaluationRun; readonly now: Date }) {
  const { measured, total } = run.progress;
  return (
    <div className={BOX}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-body font-medium">{`질의 ${count(total)}건 중 ${count(measured)}건을 쟀습니다`}</span>
        {run.started_at === null ? null : (
          <span className="text-small text-text-muted">
            {elapsed(now.getTime() - new Date(run.started_at).getTime())}
          </span>
        )}
      </div>
      <ProgressTrack label="평가 진행" measured={measured} total={total} />
      <span className="text-small text-text-muted">
        지표는 모든 질의를 잰 뒤에 한꺼번에 보입니다. 이 화면을 닫아도 평가는 계속 돕니다.
      </span>
    </div>
  );
}

function Cancelled({ run }: { readonly run: EvaluationRun }) {
  const at = run.cancelled_at ?? run.finished_at ?? run.requested_at;
  return (
    <div className={BOX}>
      <h2 className="text-body font-semibold">{cancelledSentence(run.cancelled_by, at)}</h2>
      <p className="text-small text-text-muted">{`질의 ${count(run.progress.total)}건 중 ${count(run.progress.measured)}건까지 쟀을 때입니다. 일부만 잰 값은 다른 평가와 견줄 수 없어 지표를 내지 않습니다.`}</p>
    </div>
  );
}

function Finished({ run }: { readonly run: EvaluationRun }) {
  const stages = run.metrics?.stages;
  const metrics = stages?.["rerank"] ?? stages?.["fused"];
  return (
    <div className={BOX}>
      <h2 className="text-body font-semibold">평가가 끝났습니다</h2>
      {metrics === undefined ? null : (
        <dl className="m-0 grid w-fit grid-cols-2 gap-x-6 gap-y-1 text-body">
          <dt className="text-text-muted">적중률@5</dt>
          <dd className="m-0 font-mono text-mono">{metrics.hit_at_5.toFixed(3)}</dd>
          <dt className="text-text-muted">MRR</dt>
          <dd className="m-0 font-mono text-mono">{metrics.mrr.toFixed(3)}</dd>
        </dl>
      )}
    </div>
  );
}

function State({ run, now }: { readonly run: EvaluationRun; readonly now: Date }) {
  switch (run.status) {
    case "queued":
      return <Waiting run={run} />;
    case "running":
      return <Going run={run} now={now} />;
    case "cancelled":
      return <Cancelled run={run} />;
    case "failed": {
      const { title, body } = failureSentences(run);
      return (
        <Alert tone="danger" title={title}>
          {body}
        </Alert>
      );
    }
    case "completed":
      return <Finished run={run} />;
    default:
      return null;
  }
}

function Row({ term, children }: { readonly term: string; readonly children: ReactNode }) {
  return (
    <div className="flex gap-6">
      <dt className="shrink-0 text-text-muted wide:min-w-select-min">{term}</dt>
      <dd className="m-0 min-w-0 wrap-anywhere">{children}</dd>
    </div>
  );
}

function Conditions({ run }: { readonly run: EvaluationRun }) {
  const id = useId();
  const total = `${count(run.progress.total)}건`;
  const copy =
    run.status === "running"
      ? `${total}, 시작한 때의 사본으로 잽니다`
      : run.status === "queued"
        ? `${total}, 시작을 누른 때의 사본으로 잽니다`
        : total;
  const version = run.settings?.index_version_number;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-body font-semibold">
        이 평가의 조건
      </h2>
      <dl className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-4 py-3 text-body">
        <Row term="평가 세트">{copy}</Row>
        {version === undefined ? null : (
          <Row term="색인 버전">
            {run.status === "failed" ? "시작할 때 " : ""}
            <span className="font-mono text-mono">{version}</span>
          </Row>
        )}
        <Row term="잴 곳">{run.rerank ? "리랭크 뒤까지" : "합친 뒤까지"}</Row>
      </dl>
    </section>
  );
}

export function EvaluationRunView({ run, now, onCancel, onRestart }: EvaluationRunViewProps) {
  const set = run.evaluation_set_name ?? "평가 세트";
  const base = run.knowledge_base_name ?? "지식베이스";
  const active = isActiveRun(run.status);
  const stopped = run.status === "cancelled" || run.status === "failed";
  return (
    <>
      <nav aria-label="경로" className="flex flex-wrap items-center gap-2 text-small">
        <Link href="/evaluations" className={CRUMB}>
          검색 평가
        </Link>
        <span aria-hidden="true" className="text-text-muted">
          /
        </span>
        <span className="text-text-muted wrap-anywhere">{`${set}, ${base}`}</span>
        <span aria-hidden="true" className="text-text-muted">
          /
        </span>
        <span aria-current="page" className="text-text-muted">
          {monthDayTime(run.requested_at)}
        </span>
      </nav>
      <header className="flex flex-col items-start gap-3 wide:flex-row wide:justify-between wide:gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-title wrap-anywhere">{set}</h1>
            <RunBadge status={run.status} />
          </div>
          <p className="text-body text-text-muted">{`${base} 지식베이스에서 ${startedSentence(run.started_by, run.requested_at, run.status)}`}</p>
        </div>
        {active ? (
          <Button variant="secondary" onClick={onCancel}>
            평가 취소
          </Button>
        ) : null}
        {stopped ? (
          <Button variant="secondary" onClick={onRestart}>
            같은 조건으로 다시 시작
          </Button>
        ) : null}
      </header>
      <State run={run} now={now} />
      <Conditions run={run} />
    </>
  );
}
