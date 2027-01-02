// 질의 하나의 "목록 옆" 보기(eval-screen 그려 둔 보드 miss-side). 왼쪽은 실행의 머리와 요약 숫자, 옮겨 다니는 질의 목록이고
// 오른쪽 판이 고른 질의다. 판은 단계를 탭으로 고르고, 위쪽 두 조각과 기대 근거가 든 조각만 펼쳐 두고 나머지는 단추로 편다.
// 좁은 화면에는 이 보기가 없다. 서버 요청은 모르고 처리기로 받는다.

import Link from "next/link";
import { pairHref } from "../../format/evaluationPairs";
import { useId, useState } from "react";
import type { EvaluationRun, RunQuery, RunQueryDetail } from "../../api/evaluations/runs";
import {
  evidenceBeyondTop,
  evidenceRank,
  hasNoMatchingChunk,
  hiddenRanksLabel,
  isEvidenceHit,
  measuredStages,
  OUTCOME_LABEL,
  queryKindText,
  querySentence,
  scoreText,
  stageTop,
} from "../../format/evaluationQueryResult";
import {
  finalStage,
  headerSentence,
  MISS_CAUSE_LABEL,
  type MeasuredStage,
  rankText,
  STAGE_LABEL,
} from "../../format/evaluationResults";
import { count, monthDayTime } from "../../format/time";
import { KIND_LABEL } from "../../format/evaluations";
import type { QueryView } from "../../hooks/useQueryView";
import { RunBadge } from "../molecules/RunBadge";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { Tabs, tabIdOf } from "../molecules/Tabs";
import {
  DocumentName,
  EvidenceBadge,
  ExpectedEvidence,
  HitText,
  LIST_LABEL,
  type QueryNav,
  QuerySteps,
  SectionPath,
  ViewButtons,
} from "./EvaluationQueryParts";
import { EvaluationHeadline } from "./EvaluationSummary";

const CRUMB = "text-accent hover:text-text";
const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2 align-top";
const PAGE = 50;

/** 왼쪽 목록의 한 줄. 누르면 그 질의가 오른쪽 판에 열린다. */
export interface ListedQuery {
  readonly query: RunQuery;
  readonly href: string;
}

interface EvaluationQuerySideProps {
  readonly run: EvaluationRun;
  readonly query: RunQueryDetail;
  readonly nav: QueryNav;
  /** 옮겨 다니는 질의. 아직 읽지 못했으면 null 이다. */
  readonly list: readonly ListedQuery[] | null;
  readonly view: QueryView;
  readonly onView: (view: QueryView) => void;
}

function QueryList({
  list,
  current,
  tab,
}: {
  readonly list: readonly ListedQuery[];
  readonly current: string;
  readonly tab: QueryNav["tab"];
}) {
  const id = useId();
  const label = LIST_LABEL[tab];
  const at = list.findIndex((item) => item.query.id === current);
  const [shown, setShown] = useState(() => Math.ceil(Math.max(PAGE, at + 1) / PAGE) * PAGE);
  const rest = list.length - shown;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex items-baseline gap-2">
        <h2 id={id} className="m-0 text-body font-semibold">
          {label}
        </h2>
        <span className="text-body text-text-muted">{`${count(list.length)}건`}</span>
      </div>
      <ScrollRegion label={`${label} 표`}>
        <table aria-label={label} className="w-full border-collapse text-table">
          <thead>
            <tr className="border-b border-border bg-bg">
              <th scope="col" className={`${HEAD} text-left`}>
                질의
              </th>
              <th scope="col" className={`${HEAD} text-left`}>
                {tab === "miss" ? "떨어진 곳" : "결과"}
              </th>
            </tr>
          </thead>
          <tbody>
            {list.slice(0, shown).map(({ query, href }) => (
              <tr
                key={query.id}
                className={`border-b border-border last:border-b-0 ${query.id === current ? "bg-bg-selected" : ""}`}
              >
                <td className={CELL}>
                  <div className="flex flex-col gap-1">
                    {/* 옮겨 간 화면의 첫 그림에서 주소를 읽게 전체를 새로 불러온다(`EvaluationQueryParts` 의 까닭). */}
                    <a
                      href={href}
                      aria-current={query.id === current ? "true" : undefined}
                      className="break-keep text-accent wrap-anywhere hover:text-text"
                    >
                      {query.query}
                    </a>
                    <span className="text-small text-text-muted">{queryKindText(query)}</span>
                  </div>
                </td>
                <td className={`${CELL} whitespace-nowrap`}>
                  {query.miss_cause === null
                    ? OUTCOME_LABEL[query.outcome]
                    : MISS_CAUSE_LABEL[query.miss_cause]}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollRegion>
      {rest > 0 ? (
        <button
          type="button"
          onClick={() => {
            setShown(shown + PAGE);
          }}
          className="cursor-pointer self-start py-1 text-body text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring"
        >
          {`${count(Math.min(PAGE, rest))}건 더 보기`}
        </button>
      ) : null}
    </section>
  );
}

/** 판에서 한 단계의 조각. 위쪽 둘과 기대 근거가 든 조각을 펼쳐 두고 이어진 나머지는 단추 하나로 접는다. */
function PanelHits({
  query,
  stage,
}: {
  readonly query: RunQueryDetail;
  readonly stage: MeasuredStage;
}) {
  const [opened, setOpened] = useState<ReadonlySet<number>>(new Set());
  const top = stageTop(query.hits, stage);
  const visible = top.map((hit, index) => index < 2 || isEvidenceHit(hit) || opened.has(index));
  return (
    <ol className="m-0 flex list-none flex-col gap-2 p-0">
      {top.map((hit, index) => {
        if (visible[index] === true) {
          const place = hit.stages[stage];
          return (
            <li
              key={index}
              className={`flex min-w-0 flex-col gap-1 rounded-m border bg-bg p-3 ${
                isEvidenceHit(hit) ? "border-accent" : "border-border"
              }`}
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-mono font-medium">
                  {rankText(place?.rank ?? null)}
                </span>
                <span className="font-mono text-small text-text-muted">
                  {place === undefined ? "" : scoreText(stage, place.score)}
                </span>
                <EvidenceBadge hit={hit} />
              </div>
              <span className="self-start">
                <DocumentName hit={hit} />
              </span>
              <SectionPath hit={hit} />
              <HitText hit={hit} small />
            </li>
          );
        }
        // 접힌 구간은 첫 조각의 자리에 단추 하나를 둔다.
        if (visible[index - 1] === false) {
          return null;
        }
        const end = visible.indexOf(true, index);
        const hidden = top.slice(index, end < 0 ? top.length : end);
        const ranks = hidden.map((item) => item.stages[stage]?.rank ?? 0);
        return (
          <li key={index} className="px-3">
            <button
              type="button"
              onClick={() => {
                setOpened((current) => new Set([...current, ...hidden.map((_, at) => index + at)]));
              }}
              className="cursor-pointer py-1 text-body text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring"
            >
              {hiddenRanksLabel(ranks)}
            </button>
          </li>
        );
      })}
    </ol>
  );
}

/** 처음에 고른 탭. 기대 근거가 든 조각이 위쪽 10개에 남아 있는 가장 뒤의 단계다. */
function firstStage(query: RunQueryDetail, rerank: boolean): MeasuredStage {
  const stages = measuredStages(rerank);
  const last = [...stages].reverse().find((stage) => evidenceRank(query.hits, stage) !== null);
  return last ?? finalStage(rerank);
}

function PanelStages({
  query,
  rerank,
}: {
  readonly query: RunQueryDetail;
  readonly rerank: boolean;
}) {
  const [stage, setStage] = useState<MeasuredStage>(() => firstStage(query, rerank));
  const stages = measuredStages(rerank);
  const beyond = evidenceBeyondTop(query.hits, rerank);
  if (query.hits.length === 0) {
    return <p className="m-0 text-body text-text-muted">저장된 조각이 없습니다</p>;
  }
  return (
    <div className="flex flex-col gap-3">
      <Tabs
        label="단계"
        current={stage}
        tabs={stages.map((item) => ({
          id: item,
          label: STAGE_LABEL[item],
          note: hasNoMatchingChunk(query) ? "없음" : rankText(evidenceRank(query.hits, item)),
        }))}
        onSelect={(id) => {
          const next = stages.find((item) => item === id);
          if (next !== undefined) {
            setStage(next);
          }
        }}
      />
      <div role="tabpanel" aria-labelledby={tabIdOf(stage)}>
        <PanelHits key={stage} query={query} stage={stage} />
      </div>
      {beyond.map((hit) => (
        <div
          key={query.hits.indexOf(hit)}
          role="group"
          aria-label="기대 근거가 든 조각"
          className="flex min-w-0 flex-col gap-1 rounded-m border border-accent bg-bg p-3"
        >
          <span className="text-small text-text-muted">기대 근거가 든 조각, 10위 밖</span>
          <span className="self-start">
            <DocumentName hit={hit} />
          </span>
          <SectionPath hit={hit} />
          <HitText hit={hit} small />
        </div>
      ))}
    </div>
  );
}

export function EvaluationQuerySide({
  run,
  query,
  nav,
  list,
  view,
  onView,
}: EvaluationQuerySideProps) {
  const id = useId();
  const set = run.evaluation_set_name ?? "평가 세트";
  const base = run.knowledge_base_name ?? "지식베이스";
  const kinds = [...new Set(query.evidence.map((line) => KIND_LABEL[line.kind]))].join(", ");
  return (
    <div className="flex flex-col gap-6 @split:flex-row @split:items-start">
      <div className="flex min-w-0 flex-1 flex-col gap-6">
        <nav aria-label="경로" className="flex flex-wrap items-center gap-2 text-small">
          <Link href="/evaluations" className={CRUMB}>
            검색 평가
          </Link>
          <span aria-hidden="true" className="text-text-muted">
            /
          </span>
          <Link
            href={pairHref(run.evaluation_set_id, run.knowledge_base_id)}
            className={`wrap-anywhere ${CRUMB}`}
          >{`${set}, ${base}`}</Link>
          <span aria-hidden="true" className="text-text-muted">
            /
          </span>
          <span aria-current="page" className="text-text-muted">
            {monthDayTime(run.requested_at)}
          </span>
        </nav>
        <header className="flex min-w-0 flex-col gap-2">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-title wrap-anywhere">{set}</h1>
            <RunBadge status={run.status} />
          </div>
          <p className="text-body text-text-muted">{headerSentence(run)}</p>
        </header>
        <EvaluationHeadline run={run} />
        {list === null ? (
          <p className="text-body text-text-muted">질의 목록을 아직 읽지 못했습니다.</p>
        ) : (
          <QueryList list={list} current={query.id} tab={nav.tab} />
        )}
      </div>
      <aside
        aria-labelledby={id}
        className="flex min-w-0 flex-1 flex-col gap-4 rounded-l border border-border bg-bg-raised p-6"
      >
        <div className="flex items-center justify-between gap-2">
          <span className="text-small text-text-muted">
            {nav.position === null || nav.total === null
              ? LIST_LABEL[nav.tab]
              : `${LIST_LABEL[nav.tab]} ${count(nav.total)}건 중 ${count(nav.position + 1)}번째`}
          </span>
          {/* 목록의 거르기를 주소에 싣고 돌아가므로 전체를 새로 불러온다. */}
          <a href={nav.listHref} className="text-body text-accent hover:text-text">
            닫기
          </a>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <ViewButtons view={view} wide onView={onView} />
          <QuerySteps nav={nav} />
        </div>
        <div className="flex flex-col gap-1">
          <h2 id={id} className="m-0 text-body font-semibold wrap-anywhere">
            {query.query}
          </h2>
          <p className="m-0 text-small text-text-muted">{queryKindText(query)}</p>
        </div>
        <p className="m-0 text-body">
          {query.miss_cause === null ? null : (
            <span className="font-medium">{`${MISS_CAUSE_LABEL[query.miss_cause]}. `}</span>
          )}
          {querySentence(query, run.rerank)}
        </p>
        <div className="flex flex-col gap-1 rounded-m border border-border bg-bg p-3">
          <span className="text-small text-text-muted">{`기대 근거, ${kinds}`}</span>
          <ExpectedEvidence query={query} knowledgeBase={run.knowledge_base_name} shape="value" />
        </div>
        <PanelStages key={query.id} query={query} rerank={run.rerank} />
      </aside>
    </div>
  );
}
