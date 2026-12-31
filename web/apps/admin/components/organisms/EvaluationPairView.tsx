// 짝(평가 세트와 지식베이스) 하나의 화면(eval-screen 명세 "화면", 그려 둔 보드 pair, pair-nobase, pair-drop). 머리, 떨어짐의
// 알림, 기준이 없을 때의 알림, 지금 도는 평가, 지표의 흐름(티켓 21), 지난 평가 실행의 표, 일정이다. 서버 요청은 모르고
// 처리기로 받는다.

import { Alert, Button } from "@rag-engine/ui";
import Link from "next/link";
import { useId } from "react";
import type { EvaluationSchedule } from "../../api/evaluations/schedules";
import type { RunRow } from "../../api/evaluations/runs";
import type { RequestFailure } from "../../api/failure";
import { startedSentence } from "../../format/evaluationRuns";
import { compareHref, pairSentence, runTime } from "../../format/evaluationPairs";
import { count, monthDayTime } from "../../format/time";
import { useWideScreen } from "../../hooks/useWideScreen";
import { LinkButton, linkButtonClass } from "../molecules/LinkButton";
import { ProgressTrack } from "../molecules/ProgressTrack";
import { RunBadge } from "../molecules/RunBadge";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { EvaluationPairRuns, type PairRunsProps } from "./EvaluationPairRuns";
import { EvaluationPairTrend, type PairTrendProps } from "./EvaluationPairTrend";
import { EvaluationScheduleSection } from "./EvaluationScheduleSection";

const CRUMB = "text-accent hover:text-text";

interface EvaluationPairViewProps {
  readonly setId: string;
  readonly setName: string;
  readonly knowledgeBaseName: string;
  readonly queryCount: number;
  /** 기준 실행. 정하지 않았으면 null 이다. 짝을 읽기 전에는 undefined 다. */
  readonly baseline: RunRow | null | undefined;
  /** 대기 중이거나 도는 평가. */
  readonly active: readonly RunRow[];
  /** 기준으로 정하는 요청이 가는 중이다. */
  readonly baselinePending: boolean;
  readonly onStart: () => void;
  readonly onCancel: (run: RunRow) => void;
  readonly trend: PairTrendProps;
  readonly runs: PairRunsProps;
  /** 이 짝이 떨어진 때의 알림. 떨어지지 않았으면 null 이다. */
  readonly drop: {
    readonly title: string;
    readonly body: string;
    /** 떨어진 실행의 UUID. */
    readonly runId: string;
    readonly baselineRunId: string;
  } | null;
  /** 짝의 일정. 없으면 null 이다. */
  readonly schedule: EvaluationSchedule | null;
  /** 일정으로 돈 가장 최근 실행이 기준 실행과 함께 든 질의가 없다. */
  readonly incomparable: boolean;
  /** 일정을 켜고 끄는 요청의 상태. */
  readonly toggling: boolean;
  readonly toggleFailure: RequestFailure | null;
  readonly onToggleSchedule: (enabled: boolean) => void;
  readonly onCreateSchedule: () => void;
  readonly onEditSchedule: () => void;
}

function Active({
  active,
  onCancel,
}: {
  readonly active: readonly RunRow[];
  readonly onCancel: (run: RunRow) => void;
}) {
  const id = useId();
  if (active.length === 0) {
    return null;
  }
  const running = active.some((run) => run.status === "running");
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-body font-semibold">
        {running ? "지금 도는 평가" : "기다리는 평가"}
      </h2>
      {active.map((run) => (
        <div
          key={run.id}
          className="flex flex-col gap-3 rounded-l border border-border bg-bg-raised p-4"
        >
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div className="flex min-w-0 flex-col gap-1">
              <div className="flex flex-wrap items-center gap-2">
                <RunBadge status={run.status} />
                {run.status === "running" ? (
                  <span className="whitespace-nowrap text-small">{`${count(run.progress.total)}건 중 ${count(run.progress.measured)}건`}</span>
                ) : null}
              </div>
              {run.status === "running" ? (
                <ProgressTrack
                  label="평가 진행"
                  measured={run.progress.measured}
                  total={run.progress.total}
                />
              ) : null}
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-small text-text-muted">
                {startedSentence(run.started_by, runTime(run), run.status)}
                {run.status === "queued" ? " 앞의 평가가 끝나면 시작합니다." : ""}
              </span>
              <Link href={`/evaluations/runs/${run.id}`} className={`text-body ${CRUMB}`}>
                진행 보기
              </Link>
              <Button
                variant="secondary"
                onClick={() => {
                  onCancel(run);
                }}
              >
                평가 취소
              </Button>
            </div>
          </div>
        </div>
      ))}
    </section>
  );
}

/** 기준이 없는 짝의 알림. 끝난 실행이 있으면 가장 최근의 것을 기준으로 정하는 단추를 둔다. */
function NoBaseline({
  latest,
  pending,
  onSetBaseline,
}: {
  readonly latest: RunRow | undefined;
  readonly pending: boolean;
  readonly onSetBaseline: (run: RunRow) => void;
}) {
  // 폭 320px 에서 단추가 창을 넘지 않게 좁은 폭에서는 "결과를" 을 뺀다.
  const wide = useWideScreen();
  return (
    <Alert
      tone="info"
      title="기준 실행이 없습니다"
      {...(latest === undefined
        ? {}
        : {
            actions: (
              <Button
                variant="secondary"
                loading={pending}
                onClick={() => {
                  onSetBaseline(latest);
                }}
              >
                {`${monthDayTime(runTime(latest))} ${wide ? "결과를 " : ""}기준으로 정하기`}
              </Button>
            ),
          })}
    >
      기준 실행을 정하면 그 뒤의 평가가 얼마나 오르내렸는지 보이고, 일정으로 돌린 평가가 떨어졌을 때
      알립니다.
    </Alert>
  );
}

export function EvaluationPairView({
  setId,
  setName,
  knowledgeBaseName,
  queryCount,
  baseline,
  active,
  baselinePending,
  onStart,
  onCancel,
  trend,
  runs,
  drop,
  schedule,
  incomparable,
  toggling,
  toggleFailure,
  onToggleSchedule,
  onCreateSchedule,
  onEditSchedule,
}: EvaluationPairViewProps) {
  const name = `${setName}, ${knowledgeBaseName}`;
  const latest = runs.rows?.find((run) => run.status === "completed");
  return (
    <>
      <nav aria-label="경로" className="flex flex-wrap items-center gap-2 text-small">
        <Link href="/evaluations" className={CRUMB}>
          검색 평가
        </Link>
        <span aria-hidden="true" className="text-text-muted">
          /
        </span>
        <span aria-current="page" className="text-text-muted wrap-anywhere">
          {name}
        </span>
      </nav>
      <ScreenHeader
        title={name}
        description={pairSentence(
          queryCount,
          knowledgeBaseName,
          baseline === null || baseline === undefined ? null : runTime(baseline),
        )}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <LinkButton href={`/evaluations/sets/${setId}`}>평가 세트 보기</LinkButton>
            <Button variant="primary" onClick={onStart}>
              평가 시작
            </Button>
          </div>
        }
      />
      {drop === null ? null : (
        <Alert
          tone="warning"
          title={drop.title}
          actions={
            // 비교 화면은 주소를 첫 그림에서 읽으므로 전체를 새로 불러온다.
            <a
              href={compareHref(drop.baselineRunId, drop.runId)}
              className={linkButtonClass("secondary")}
            >
              기준과 비교
            </a>
          }
        >
          {drop.body}
        </Alert>
      )}
      {baseline === null ? (
        <NoBaseline latest={latest} pending={baselinePending} onSetBaseline={runs.onSetBaseline} />
      ) : null}
      <Active active={active} onCancel={onCancel} />
      <EvaluationPairTrend setName={setName} baseline={baseline} {...trend} />
      <EvaluationPairRuns {...runs} />
      <EvaluationScheduleSection
        schedule={schedule}
        incomparable={incomparable}
        toggling={toggling}
        toggleFailure={toggleFailure}
        onToggle={onToggleSchedule}
        onCreate={onCreateSchedule}
        onEdit={onEditSchedule}
      />
    </>
  );
}
