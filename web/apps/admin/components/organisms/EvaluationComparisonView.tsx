// 두 실행 비교의 본문(eval-screen 명세 "비교", 그려 둔 보드 compare). 경로와 머리, 왼쪽과 오른쪽을 고르는 칸, 달라진 조건,
// 지표, 순위가 바뀐 질의다. 서버 요청은 모르고 처리기로 받는다.

import { Button, Progress } from "@rag-engine/ui";
import Link from "next/link";
import { useId, type ReactNode } from "react";
import type { Comparison, ComparisonStage, RankedQuery } from "../../api/evaluations/runs";
import {
  CHANGES,
  type Change,
  CHANGE_LABEL,
  countSentences,
  isChange,
  isComparisonStage,
  rankChange,
  rankSentence,
  runColumn,
} from "../../format/evaluationComparison";
import { pairHref } from "../../format/evaluationPairs";
import { queryKindText } from "../../format/evaluationQueryResult";
import { rankText, STAGE_LABEL } from "../../format/evaluationResults";
import { count } from "../../format/time";
import { DELTA_COLOR, DeltaArrow } from "../molecules/Delta";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { SelectField, type SelectOption } from "../molecules/SelectField";
import { Tabs, tabIdOf } from "../molecules/Tabs";
import {
  CELL,
  ConditionsTable,
  GroupTable,
  HEAD,
  MetricsTable,
} from "./EvaluationComparisonTables";

const CRUMB = "text-accent hover:text-text";

/** 비교에 든 짝. 경로의 가운데 조각이 오른쪽 실행의 짝으로 간다. */
export interface ComparedPair {
  readonly setId: string;
  readonly knowledgeBaseId: string;
  readonly name: string;
}

interface EvaluationComparisonViewProps {
  /** 견준 결과. 읽기 전에는 null 이다. */
  readonly comparison: Comparison | null;
  /** 읽는 중이다. */
  readonly reading: boolean;
  /** 고른 단계. 그 단계의 값을 아직 읽는 동안에도 단계 칸이 고른 값을 보인다. 고르지 않았으면 null 이다. */
  readonly pendingStage: ComparisonStage | null;
  /** 마지막으로 읽은 결과의 짝. 아직 없으면 null 이다. */
  readonly pair: ComparedPair | null;
  readonly left: string;
  readonly right: string;
  /** 두 고르는 칸의 선택지. */
  readonly options: readonly SelectOption[];
  readonly onRuns: (left: string, right: string) => void;
  readonly onStage: (stage: ComparisonStage) => void;
  readonly change: Change;
  readonly onChange: (change: Change) => void;
}

function Section({
  title,
  note,
  aside,
  children,
}: {
  readonly title: string;
  readonly note?: string;
  readonly aside?: ReactNode;
  readonly children: ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-1">
          <h2 id={id} className="text-body font-semibold">
            {title}
          </h2>
          {note === undefined ? null : <p className="text-small text-text-muted">{note}</p>}
        </div>
        {aside}
      </div>
      {children}
    </section>
  );
}

function Crumbs({ pair }: { readonly pair: ComparedPair | null }) {
  const separator = (
    <span aria-hidden="true" className="text-text-muted">
      /
    </span>
  );
  return (
    <nav aria-label="경로" className="flex flex-wrap items-center gap-2 text-small">
      <Link href="/evaluations" className={CRUMB}>
        검색 평가
      </Link>
      {separator}
      {pair === null ? null : (
        <>
          <Link
            href={pairHref(pair.setId, pair.knowledgeBaseId)}
            className={`wrap-anywhere ${CRUMB}`}
          >
            {pair.name}
          </Link>
          {separator}
        </>
      )}
      <span aria-current="page" className="text-text-muted">
        비교
      </span>
    </nav>
  );
}

function Selectors({
  left,
  right,
  options,
  onRuns,
}: Pick<EvaluationComparisonViewProps, "left" | "right" | "options" | "onRuns">) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <SelectField
        label="왼쪽"
        value={left}
        options={options}
        onChange={(value) => {
          onRuns(value, right);
        }}
      />
      <Button
        variant="secondary"
        onClick={() => {
          onRuns(right, left);
        }}
      >
        좌우 바꾸기
      </Button>
      <SelectField
        label="오른쪽"
        value={right}
        options={options}
        onChange={(value) => {
          onRuns(left, value);
        }}
      />
    </div>
  );
}

function Rank({ rank }: { readonly rank: number | null }) {
  return rank === null ? (
    <span className="text-small text-text-muted">{rankText(rank)}</span>
  ) : (
    <span className="font-mono text-mono">{rankText(rank)}</span>
  );
}

function RankRow({
  change,
  query,
  rightRunId,
}: {
  readonly change: Change;
  readonly query: RankedQuery;
  readonly rightRunId: string;
}) {
  const { direction, text } = rankChange(change, query);
  return (
    <tr className="border-b border-border last:border-b-0">
      <td className={CELL}>
        <div className="flex min-w-cell-min flex-col gap-1 wide:min-w-cell-max">
          {/* 질의 화면은 주소를 첫 그림에서 읽으므로 전체를 새로 불러온다. */}
          <a
            href={`/evaluations/runs/${rightRunId}/queries/${query.right_run_query_id}`}
            className="break-keep text-accent wrap-anywhere hover:text-text"
          >
            {query.query}
          </a>
          <span className="text-small text-text-muted">{queryKindText(query)}</span>
        </div>
      </td>
      <td className={`${CELL} whitespace-nowrap text-right`}>
        <Rank rank={query.left_rank} />
      </td>
      <td className={`${CELL} whitespace-nowrap text-right`}>
        <Rank rank={query.right_rank} />
      </td>
      <td className={`${CELL} whitespace-nowrap text-right`}>
        <span className={`inline-flex items-center gap-1 text-small ${DELTA_COLOR[direction]}`}>
          <DeltaArrow direction={direction} />
          {text}
        </span>
      </td>
    </tr>
  );
}

function RankChanges({
  comparison,
  change,
  onChange,
}: {
  readonly comparison: Comparison;
  readonly change: Change;
  readonly onChange: (change: Change) => void;
}) {
  const group = comparison.rank_changes[change];
  return (
    <Section title="순위가 바뀐 질의" note={rankSentence(comparison.stage)}>
      <Tabs
        label="순위가 바뀐 질의"
        scroll
        tabs={CHANGES.map((id) => ({
          id,
          label: CHANGE_LABEL[id],
          count: count(comparison.rank_changes[id].total),
        }))}
        current={change}
        onSelect={(next) => {
          if (isChange(next)) {
            onChange(next);
          }
        }}
      />
      <div role="tabpanel" aria-labelledby={tabIdOf(change)} className="flex flex-col gap-2">
        {group.queries.length === 0 ? (
          <p className="text-body text-text-muted">해당하는 질의가 없습니다.</p>
        ) : (
          <ScrollRegion label={`${CHANGE_LABEL[change]} 질의 표`}>
            <table
              aria-label={`${CHANGE_LABEL[change]} 질의`}
              className="w-full border-collapse text-table"
            >
              <thead>
                <tr className="border-b border-border bg-bg">
                  <th scope="col" className={`${HEAD} text-left`}>
                    질의
                  </th>
                  <th scope="col" className={`${HEAD} text-right`}>
                    {runColumn(comparison.left, comparison.right)}
                  </th>
                  <th scope="col" className={`${HEAD} text-right`}>
                    {runColumn(comparison.right, comparison.left)}
                  </th>
                  <th scope="col" className={`${HEAD} text-right`}>
                    차이
                  </th>
                </tr>
              </thead>
              <tbody>
                {group.queries.map((query) => (
                  <RankRow
                    key={query.right_run_query_id}
                    change={change}
                    query={query}
                    rightRunId={comparison.right.run_id}
                  />
                ))}
              </tbody>
            </table>
          </ScrollRegion>
        )}
        {group.total > group.queries.length ? (
          <p className="text-small text-text-muted">{`전체 ${count(group.total)}건 가운데 처음 ${count(group.queries.length)}건을 보입니다.`}</p>
        ) : null}
      </div>
    </Section>
  );
}

export function EvaluationComparisonView({
  comparison,
  reading,
  pendingStage,
  pair,
  left,
  right,
  options,
  onRuns,
  onStage,
  change,
  onChange,
}: EvaluationComparisonViewProps) {
  return (
    <>
      <Crumbs pair={pair} />
      <ScreenHeader
        title="평가 실행 비교"
        {...(comparison === null ? {} : { description: countSentences(comparison.query_counts) })}
      />
      <Selectors left={left} right={right} options={options} onRuns={onRuns} />
      {comparison === null ? (
        reading ? (
          <Progress value={null} label="비교를 읽는 중" />
        ) : null
      ) : (
        <>
          <Section title="달라진 조건">
            <ConditionsTable comparison={comparison} />
          </Section>
          {comparison.metrics === null ? null : (
            <Section
              title="지표"
              note="둘 다 잰 단계만 고를 수 있습니다. 함께 든 질의만으로 다시 계산한 값이라 평가 하나의 화면에 보이는 값과 조금 다를 수 있습니다."
              aside={
                <SelectField
                  label="단계"
                  hideLabel
                  value={pendingStage ?? comparison.stage}
                  options={comparison.comparable_stages.flatMap((stage) =>
                    isComparisonStage(stage) ? [{ value: stage, label: STAGE_LABEL[stage] }] : [],
                  )}
                  onChange={(value) => {
                    if (isComparisonStage(value)) {
                      onStage(value);
                    }
                  }}
                />
              }
            >
              <div className="flex flex-col gap-6 wide:grid wide:grid-cols-2 wide:items-start">
                <div className="min-w-0">
                  <MetricsTable comparison={comparison} metrics={comparison.metrics} />
                </div>
                <div className="min-w-0">
                  <GroupTable comparison={comparison} />
                </div>
              </div>
            </Section>
          )}
          <RankChanges comparison={comparison} change={change} onChange={onChange} />
        </>
      )}
    </>
  );
}
