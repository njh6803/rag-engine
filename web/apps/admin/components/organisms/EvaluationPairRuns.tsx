// 짝 화면의 지난 평가 실행 표(eval-screen 명세 "화면", 그려 둔 보드 pair, pair-nobase). 끝났거나 멈춘 실행만 담고, 줄마다
// 상태에 따라 되는 것만 담은 ⋯ 메뉴를 둔다. 끝난 실행 둘을 골라 비교로 간다. 서버 요청은 모르고 처리기로 받는다.

import { Icon, Progress } from "@rag-engine/ui";
import Link from "next/link";
import { useId } from "react";
import { RUN_PAGE_SIZE, type RunRow } from "../../api/evaluations/runs";
import { isActiveRun, notStartedTitle } from "../../format/evaluationRuns";
import { finalStage, starterText } from "../../format/evaluationResults";
import { compareHref, comparedCountSentence, runTime } from "../../format/evaluationPairs";
import { count, monthDayTime } from "../../format/time";
import { Delta } from "../molecules/Delta";
import { linkButtonClass } from "../molecules/LinkButton";
import { MoreRows } from "../molecules/MoreRows";
import { RunBadge } from "../molecules/RunBadge";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { EvaluationMenu } from "./EvaluationMenu";
import { runMenuItems } from "./evaluationRunMenu";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2";
const FLAG =
  "inline-flex h-badge items-center rounded-s border border-border px-2 text-badge whitespace-nowrap text-text-muted";

export interface PairRunsProps {
  /** 읽은 줄(도는 것 포함). 읽은 적이 없으면 null 이다. */
  readonly rows: readonly RunRow[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  readonly hasMore: boolean;
  readonly loadingMore: boolean;
  readonly moreFailure: unknown;
  readonly onMore: () => void;
  /** 비교할 것으로 고른 실행의 UUID. 둘까지다. */
  /** 비교하려고 고른 실행. 읽은 줄 밖으로 밀린 실행도 든다. */
  readonly selected: readonly RunRow[];
  readonly onToggle: (run: RunRow) => void;
  /** 보관 날수의 문장. 날수를 읽기 전에는 null 이다. */
  readonly retention: string | null;
  /** 일정으로 돌아 떨어진 실행의 UUID. 없으면 null 이다. */
  readonly droppedRunId: string | null;
  readonly onSetBaseline: (run: RunRow) => void;
  readonly onRestart: (run: RunRow) => void;
  readonly onDelete: (run: RunRow) => void;
}

/** 지표 칸. 값이 없는 실행은 "없음"이다. */
function MetricCell({
  value,
  delta,
}: {
  readonly value: number | undefined;
  readonly delta: number | undefined;
}) {
  return (
    <td className={`${CELL} text-right`}>
      {value === undefined ? (
        <span className="text-small text-text-muted">없음</span>
      ) : (
        <span className="inline-flex items-center justify-end gap-2 whitespace-nowrap">
          {delta === undefined ? null : <Delta delta={delta} />}
          <span className="font-mono text-mono font-medium">{value.toFixed(3)}</span>
        </span>
      )}
    </td>
  );
}

function Row({ run, props }: { readonly run: RunRow; readonly props: PairRunsProps }) {
  const time = monthDayTime(runTime(run));
  const chosen = props.selected.some((picked) => picked.id === run.id);
  const completed = run.status === "completed";
  const stage = finalStage(run.rerank);
  const metrics = completed ? run.metrics?.stages[stage] : undefined;
  const delta = run.baseline_comparison?.stages[stage];
  return (
    <tr className={`border-b border-border last:border-b-0${chosen ? " bg-bg-selected" : ""}`}>
      <td className={CELL}>
        <input
          type="checkbox"
          aria-label={`${time} 고르기`}
          checked={chosen}
          disabled={!completed || (!chosen && props.selected.length >= 2)}
          onChange={() => {
            props.onToggle(run);
          }}
          className="size-4 cursor-pointer accent-accent disabled:cursor-not-allowed"
        />
      </td>
      <td className={`${CELL} whitespace-nowrap`}>
        <Link
          href={`/evaluations/runs/${run.id}`}
          className="font-mono text-mono text-accent hover:text-text"
        >
          {time}
        </Link>
      </td>
      <td className={CELL}>
        <span className="flex flex-wrap items-center gap-2">
          <RunBadge status={run.status} />
          {run.is_baseline ? <span className={FLAG}>기준</span> : null}
          {props.droppedRunId === run.id ? (
            <span className="inline-flex items-center gap-1 text-small whitespace-nowrap">
              <span className="inline-flex text-warning">
                <Icon name="triangle-alert" size="14" />
              </span>
              떨어짐
            </span>
          ) : null}
        </span>
        {run.status === "not_started" ? (
          <span className="block text-small whitespace-nowrap text-text-muted">
            {notStartedTitle(run.not_started_reason)}
          </span>
        ) : null}
      </td>
      <MetricCell value={metrics?.hit_at_5} delta={delta?.hit_at_5} />
      <MetricCell value={metrics?.mrr} delta={delta?.mrr} />
      <td className={`${CELL} whitespace-nowrap text-small text-text-muted`}>
        {starterText(run.started_by)}
      </td>
      <td className={`${CELL} text-right`}>
        <EvaluationMenu
          label={`${time} 실행의 동작`}
          items={runMenuItems(run, {
            onSetBaseline: () => {
              props.onSetBaseline(run);
            },
            onRestart: () => {
              props.onRestart(run);
            },
            onDelete: () => {
              props.onDelete(run);
            },
          })}
        />
      </td>
    </tr>
  );
}

function Table({
  past,
  props,
}: {
  readonly past: readonly RunRow[];
  readonly props: PairRunsProps;
}) {
  return (
    <ScrollRegion label="지난 평가 실행 표">
      <table aria-label="지난 평가 실행" className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <th scope="col" className={HEAD}>
              <span className="sr-only">고르기</span>
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              시작
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              상태
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              적중률@5
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              MRR
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              시작한 것
            </th>
            <th scope="col" className={HEAD}>
              <span className="sr-only">동작</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {past.map((run) => (
            <Row key={run.id} run={run} props={props} />
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}

/**
 * 둘을 골랐을 때의 "비교". 앞의 실행이 왼쪽이다. 비교 화면은 주소를 첫 그림에서 읽으므로 전체를 새로 불러온다. 고른 건수의
 * 글은 처음부터 있는 상태 영역에 두어 화면 읽기 프로그램이 바뀐 것을 읽게 한다.
 */
function Compare({ selected }: { readonly selected: readonly RunRow[] }) {
  const [left, right] = selected.toSorted((a, b) => runTime(a).localeCompare(runTime(b)));
  return (
    <div className="flex flex-wrap items-center gap-3">
      <span
        role="status"
        className={selected.length === 0 ? "text-small text-text-muted" : "text-body"}
      >
        {selected.length === 0
          ? "둘을 고르면 나란히 비교할 수 있습니다"
          : `${count(selected.length)}건을 골랐습니다.`}
      </span>
      {left === undefined || right === undefined ? null : (
        <a href={compareHref(left.id, right.id)} className={linkButtonClass("secondary")}>
          비교
        </a>
      )}
    </div>
  );
}

export function EvaluationPairRuns(props: PairRunsProps) {
  const id = useId();
  const { rows } = props;
  const past = rows === null ? null : rows.filter((run) => !isActiveRun(run.status));
  const comparedText = past === null ? null : comparedCountSentence(past);
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-2">
          <h2 id={id} className="text-body font-semibold">
            지난 평가 실행
          </h2>
          {past === null || props.hasMore ? null : (
            <span className="text-body text-text-muted">{`${count(past.length)}건`}</span>
          )}
        </div>
        {past === null || past.length === 0 ? null : <Compare selected={props.selected} />}
      </div>
      {past === null ? (
        props.reading ? (
          <Progress value={null} label="지난 평가 실행을 읽는 중" />
        ) : null
      ) : past.length === 0 && !props.hasMore ? (
        <p className="text-body text-text-muted">지난 평가 실행이 없습니다.</p>
      ) : (
        <Table past={past} props={props} />
      )}
      {props.hasMore ? (
        <MoreRows
          size={RUN_PAGE_SIZE}
          failure={props.moreFailure}
          failureTitle="지난 평가 실행을 더 읽지 못했습니다"
          loading={props.loadingMore}
          onMore={props.onMore}
        />
      ) : null}
      {comparedText === null ? null : <p className="text-small text-text-muted">{comparedText}</p>}
      {props.retention === null ? null : (
        <p className="text-small text-text-muted">{props.retention}</p>
      )}
    </section>
  );
}
