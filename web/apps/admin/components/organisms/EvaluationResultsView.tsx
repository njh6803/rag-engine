// 평가 결과 탭의 본문(eval-screen 명세 "화면", 그려 둔 보드 eval, eval-m). 평가 세트와 지식베이스의 짝마다 한 줄이고, 최근에 끝난
// 평가의 지표와 기준 실행과 견준 오르내림, 도는 평가의 진행이 선다. 좁은 폭에서는 같은 요소를 CSS 로 세로로 쌓고, 표의 뜻이
// CSS 에 흔들리지 않게 역할(role)을 적는다. 서버 요청은 모르고 처리기로 받는다. 일정으로 돈 평가가 실패한 짝은 "최근 평가"에
// 실패 배지와 그 회차의 때가 함께 선다(보드 eval-round-failed). 일정이 있는 짝은 "다음 일정" 칸에 다음 실행
// 시각과 되풀이를 적는다. 작은 그래프는 뒤의 티켓(21)이 더한다.

import { Progress } from "@rag-engine/ui";
import Link from "next/link";
import type { ReactNode } from "react";
import type { EvaluationPair } from "../../api/evaluations/runs";
import type { EvaluationAttention } from "../../api/evaluations/schedules";
import { pairHref } from "../../format/evaluationPairs";
import { stageName } from "../../format/evaluationRuns";
import { scheduleCadence } from "../../format/evaluationSchedules";
import { count, monthDayTime } from "../../format/time";
import { Delta } from "../molecules/Delta";
import { ProgressTrack } from "../molecules/ProgressTrack";
import { RunBadge } from "../molecules/RunBadge";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "wide:table-cell wide:px-3 wide:py-2 wide:align-top";
const LABEL = "text-small text-text-muted wide:hidden";

interface EvaluationResultsViewProps {
  /** "확인 필요"의 항목. 실패 항목의 짝에 배지를 붙인다. */
  readonly failures: readonly EvaluationAttention[];
  /** 읽은 적이 없으면 null 이다. */
  readonly pairs: readonly EvaluationPair[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  /** 기준 실행으로 정하는 요청이 가는 중이다. */
  readonly pending: boolean;
  readonly onSetBaseline: (runId: string) => void;
}

function Metric({
  label,
  value,
  delta,
}: {
  readonly label: string;
  readonly value: number | null | undefined;
  readonly delta: number | undefined;
}) {
  return (
    <td
      role="cell"
      className={`flex items-center justify-between gap-2 py-1 ${CELL} wide:text-right`}
    >
      <span className={LABEL}>{label}</span>
      <span className="inline-flex items-center justify-end gap-2 whitespace-nowrap">
        {delta === undefined ? null : <Delta delta={delta} />}
        <span className="font-mono text-mono font-medium">
          {value === null || value === undefined ? "-" : value.toFixed(3)}
        </span>
      </span>
    </td>
  );
}

function Recent({
  pair,
  failed,
  pending,
  onSetBaseline,
}: {
  readonly pair: EvaluationPair;
  /** 일정으로 돈 이 짝의 실패 항목. 없으면 undefined 다. */
  readonly failed: EvaluationAttention | undefined;
  readonly pending: boolean;
  readonly onSetBaseline: (runId: string) => void;
}) {
  const latest = pair.latest_run;
  const active = pair.active_run;
  const startedAt = latest === null ? null : (latest.started_at ?? latest.finished_at);
  let done: ReactNode = <span className="text-small text-text-muted">끝난 평가 없음</span>;
  if (latest !== null && startedAt !== null) {
    done = (
      <span className="flex flex-col">
        <Link
          href={`/evaluations/runs/${latest.run_id}`}
          className="font-mono text-mono text-accent hover:text-text"
        >
          {monthDayTime(startedAt)}
        </Link>
        <span className="text-small text-text-muted">{stageName(latest.stage)}</span>
      </span>
    );
  }
  return (
    <td role="cell" className={`py-1 ${CELL}`}>
      <div className="flex flex-col gap-2">
        <span className={LABEL}>최근 평가</span>
        {done}
        {failed === undefined ? null : (
          <Link
            href={`/evaluations/runs/${failed.run_id}`}
            className="flex flex-wrap items-center gap-2 text-text hover:text-accent"
          >
            <RunBadge status="failed" />
            <span className="font-mono text-mono">
              {monthDayTime(failed.started_at ?? failed.requested_at)}
            </span>
          </Link>
        )}
        {latest === null || startedAt === null || pair.has_baseline ? null : (
          <span className="flex flex-col items-start gap-1">
            <span className="text-small text-text-muted">기준 실행이 없습니다</span>
            <button
              type="button"
              disabled={pending}
              aria-label={`${pair.evaluation_set_name}의 ${monthDayTime(startedAt)} 결과를 기준으로 정하기`}
              onClick={() => {
                onSetBaseline(latest.run_id);
              }}
              className="cursor-pointer whitespace-nowrap py-1 text-body text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring disabled:cursor-not-allowed disabled:text-text-disabled"
            >
              기준으로 정하기
            </button>
          </span>
        )}
        {active === null ? null : (
          <Link
            href={`/evaluations/runs/${active.run_id}`}
            className="flex flex-col gap-1 text-text hover:text-accent"
          >
            <span className="flex flex-wrap items-center gap-2">
              <RunBadge status={active.status} />
              <span className="whitespace-nowrap text-small">{`${count(active.progress.total)}건 중 ${count(active.progress.measured)}건`}</span>
            </span>
            {active.status === "running" ? (
              <ProgressTrack
                label="평가 진행"
                measured={active.progress.measured}
                total={active.progress.total}
              />
            ) : null}
          </Link>
        )}
      </div>
    </td>
  );
}

function NextSchedule({ pair }: { readonly pair: EvaluationPair }) {
  const { schedule } = pair;
  let content: ReactNode;
  if (schedule === null) {
    content = <span className="text-small text-text-muted">일정 없음</span>;
  } else if (schedule.next_run_at === null) {
    content = <span className="text-small text-text-muted">일정 꺼짐</span>;
  } else {
    const cadence = scheduleCadence(schedule.schedule);
    content = (
      <span className="flex flex-col items-end wide:items-start">
        <span className="font-mono text-mono">{monthDayTime(schedule.next_run_at)}</span>
        <span
          className={`text-small wrap-anywhere text-text-muted${cadence.raw ? " font-mono" : ""}`}
        >
          {cadence.text}
        </span>
      </span>
    );
  }
  return (
    <td role="cell" className={`flex items-start justify-between gap-2 py-1 ${CELL}`}>
      <span className={LABEL}>다음 일정</span>
      {content}
    </td>
  );
}

export function EvaluationResultsView({
  failures,
  pairs,
  reading,
  pending,
  onSetBaseline,
}: EvaluationResultsViewProps) {
  if (pairs === null) {
    return reading ? <Progress value={null} label="평가 결과를 읽는 중" /> : null;
  }
  if (pairs.length === 0) {
    return (
      <div className="flex flex-col items-start gap-2 rounded-l border border-border bg-bg-raised p-6">
        <h2 className="text-body font-semibold">아직 돌린 평가가 없습니다</h2>
        <p className="text-body text-text-muted">
          "평가 시작"에서 평가 세트와 지식베이스를 고르면 결과가 여기에 짝마다 한 줄씩 보입니다.
        </p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <div className="rounded-l border border-border bg-bg-raised">
        <table
          role="table"
          aria-label="세트와 지식베이스마다의 결과"
          className="block w-full border-collapse text-table wide:table"
        >
          <thead
            role="rowgroup"
            className="hidden border-b border-border bg-bg wide:table-header-group"
          >
            <tr role="row">
              <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
                평가 세트와 지식베이스
              </th>
              <th role="columnheader" scope="col" className={`${HEAD} text-right`}>
                적중률@5
              </th>
              <th role="columnheader" scope="col" className={`${HEAD} text-right`}>
                MRR
              </th>
              <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
                최근 평가
              </th>
              <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
                다음 일정
              </th>
            </tr>
          </thead>
          <tbody role="rowgroup" className="block wide:table-row-group">
            {pairs.map((pair) => {
              const latest = pair.latest_run;
              const delta =
                latest === null ? undefined : latest.baseline_comparison?.stages[latest.stage];
              return (
                <tr
                  key={`${pair.evaluation_set_id}/${pair.knowledge_base_id}`}
                  role="row"
                  className="flex flex-col border-b border-border px-4 py-3 last:border-b-0 wide:table-row wide:p-0"
                >
                  <td role="cell" className={`py-1 ${CELL}`}>
                    <div className="flex flex-col">
                      <Link
                        href={pairHref(pair.evaluation_set_id, pair.knowledge_base_id)}
                        className="font-medium text-accent wrap-anywhere hover:text-text"
                      >
                        {pair.evaluation_set_name}
                      </Link>
                      <span className="text-small text-text-muted wrap-anywhere">{`${pair.knowledge_base_name}, 질의 ${count(pair.query_count)}건`}</span>
                    </div>
                  </td>
                  <Metric label="적중률@5" value={latest?.hit_at_5} delta={delta?.hit_at_5} />
                  <Metric label="MRR" value={latest?.mrr} delta={delta?.mrr} />
                  <Recent
                    pair={pair}
                    failed={failures.find(
                      (item) =>
                        item.kind === "failure" &&
                        item.evaluation_set_id === pair.evaluation_set_id &&
                        item.knowledge_base_id === pair.knowledge_base_id,
                    )}
                    pending={pending}
                    onSetBaseline={onSetBaseline}
                  />
                  <NextSchedule pair={pair} />
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-small text-text-muted">
        적중률@5는 위쪽 5개 안에 기대 근거가 든 질의의 비율이고, MRR은 기대 근거가 위에 올수록 1에
        가까워지는 값입니다. 화살표는 기준 실행과 견준 차이입니다.
      </p>
    </div>
  );
}
