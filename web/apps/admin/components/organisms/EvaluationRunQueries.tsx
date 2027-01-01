// 끝난 평가의 질의 목록 탭 셋(eval-screen 명세 "화면"의 "결과", 그려 둔 보드 run-miss, run-noeval, run-all). "놓친 질의" 는
// 떨어진 곳마다 묶은 수와 표, "평가할 수 없음" 은 맞지 않는 기대 근거마다의 까닭, "모든 질의" 는 결과와 단계마다의 순위다.
// 순위는 기대 근거가 든 조각의 순위다. "놓친 질의"와 "모든 질의"의 질의를 누르면 질의 하나의 화면으로 간다(티켓 15). 서버 요청은
// 모르고 처리기로 받는다.

import { Icon, Progress } from "@rag-engine/ui";
import Link from "next/link";
import { useId, type ReactNode } from "react";
import type { EvaluationRun, RunQuery, RunQueryFilter } from "../../api/evaluations/runs";
import { isQueryStyle, problemSentence, STYLE_OPTIONS } from "../../format/evaluations";
import {
  finalStage,
  isMissCause,
  isRunOutcome,
  type MeasuredStage,
  MISS_CAUSE_LABEL,
  missCauseDescription,
  missCauses,
  missedTotal,
  rankText,
  STAGE_LABEL,
} from "../../format/evaluationResults";
import {
  measuredStages,
  OUTCOME_LABEL,
  queryKindText,
  SHORT_STAGE,
} from "../../format/evaluationQueryResult";
import { runQueryAddress } from "../../format/evaluationResultAddress";
import { count } from "../../format/time";
import { MoreRows } from "../molecules/MoreRows";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { SelectField } from "../molecules/SelectField";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2 align-top";
// 꼬리표에는 쉼표를 쓸 수 없어, 쉼표 하나는 어느 꼬리표와도 겹치지 않는 "꼬리표 없음" 이다.
const UNTAGGED = ",";

/** 질의 목록 탭이 함께 받는 것. */
export interface RunQueriesProps {
  readonly run: EvaluationRun;
  readonly filter: RunQueryFilter;
  /** 보일 질의. 아직 읽지 못했으면 null 이다. */
  readonly queries: readonly RunQuery[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  readonly hasMore: boolean;
  readonly loadingMore: boolean;
  /** 다음 쪽을 읽지 못한 까닭. 실패가 없으면 null 이다. */
  readonly moreFailure: unknown;
  readonly onFilter: (filter: RunQueryFilter) => void;
  readonly onMore: () => void;
}

function Section({
  title,
  total,
  note,
  children,
}: {
  readonly title: string;
  readonly total: number;
  readonly note: string;
  readonly children: ReactNode;
}) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <div className="flex items-baseline gap-2">
          <h2 id={id} className="text-body font-semibold">
            {title}
          </h2>
          <span className="text-body text-text-muted">{`${count(total)}건`}</span>
        </div>
        <p className="text-small text-text-muted">{note}</p>
      </div>
      {children}
    </section>
  );
}

/** 문체와 꼬리표의 거르기. 그 탭만의 거르기는 `children` 으로 더한다. */
export function Filters({
  run,
  filter,
  onFilter,
  children = null,
}: Pick<RunQueriesProps, "run" | "filter" | "onFilter"> & { readonly children?: ReactNode }) {
  const known = run.query_tags;
  // 주소의 꼬리표가 목록에 없어도 고른 채로 보인다.
  const names = filter.tag === null || known.includes(filter.tag) ? known : [filter.tag, ...known];
  return (
    <div className="flex flex-wrap items-center gap-3">
      <SelectField
        label="문체"
        hideLabel
        value={filter.style ?? ""}
        options={[{ value: "", label: "모든 문체" }, ...STYLE_OPTIONS]}
        onChange={(value) => {
          onFilter({ ...filter, style: isQueryStyle(value) ? value : null });
        }}
      />
      <SelectField
        label="꼬리표"
        hideLabel
        value={filter.untagged ? UNTAGGED : (filter.tag ?? "")}
        options={[
          { value: "", label: "모든 꼬리표" },
          ...names.map((tag) => ({ value: tag, label: tag })),
          { value: UNTAGGED, label: "꼬리표 없음" },
        ]}
        onChange={(value) => {
          const untagged = value === UNTAGGED;
          onFilter({ ...filter, untagged, tag: untagged || value === "" ? null : value });
        }}
      />
      {children}
    </div>
  );
}

/** 질의의 글과 문체, 꼬리표. 글을 누르면 질의 하나의 화면으로 간다. */
function QueryText({ query, href }: { readonly query: RunQuery; readonly href: string }) {
  return (
    <div className="flex min-w-cell-min flex-col gap-1 wide:min-w-cell-max">
      {/* 링크를 눌러 넘어간 첫 그림에서 주소의 탭과 거르기를 읽게 전체를 새로 불러온다(`Link` 를 쓰지 않는 까닭은
          `.scratch/eval-screen/probes/link-address/`). */}
      <a href={href} className="break-keep text-accent wrap-anywhere hover:text-text">
        {query.query}
      </a>
      <span className="text-small text-text-muted">{queryKindText(query)}</span>
    </div>
  );
}

/** 잰 단계의 순위 칸. 평가할 수 없는 질의는 순위가 없다. */
function RankCells({
  query,
  stages,
}: {
  readonly query: RunQuery;
  readonly stages: readonly MeasuredStage[];
}) {
  return stages.map((stage) => {
    const rank = query.first_ranks[stage];
    return (
      <td key={stage} className={`${CELL} whitespace-nowrap text-right`}>
        {rank === undefined ? (
          <span className="text-text-muted">없음</span>
        ) : rank === null ? (
          <span className="text-small text-text-muted">{rankText(rank)}</span>
        ) : (
          <span className="font-mono text-mono">{rankText(rank)}</span>
        )}
      </td>
    );
  });
}

function RankHeads({ run }: { readonly run: EvaluationRun }) {
  return measuredStages(run.rerank).map((stage) => (
    <th key={stage} scope="col" className={`${HEAD} text-right`}>
      {SHORT_STAGE[stage]}
    </th>
  ));
}

/** 질의 목록의 읽는 중, 빈 목록, 표, "50건 더 보기". */
function Rows({
  queries,
  reading,
  hasMore,
  loadingMore,
  moreFailure,
  onMore,
  empty,
  children,
}: Pick<
  RunQueriesProps,
  "queries" | "reading" | "hasMore" | "loadingMore" | "moreFailure" | "onMore"
> & { readonly empty: string; readonly children: (rows: readonly RunQuery[]) => ReactNode }) {
  if (queries === null) {
    return reading ? <Progress value={null} label="질의를 읽는 중" /> : null;
  }
  return (
    <>
      {queries.length === 0 ? (
        <p className="text-body text-text-muted">{empty}</p>
      ) : (
        children(queries)
      )}
      {hasMore ? (
        <MoreRows
          failure={moreFailure}
          failureTitle="질의를 더 읽지 못했습니다"
          loading={loadingMore}
          onMore={onMore}
        />
      ) : null}
    </>
  );
}

function isFiltered(filter: RunQueryFilter): boolean {
  return (
    filter.style !== null ||
    filter.tag !== null ||
    filter.untagged ||
    filter.missCause !== null ||
    filter.outcome !== null
  );
}

/** 떨어진 곳마다의 수와 설명. 이름을 누르면 그곳의 질의만 거른다. */
function CauseSummary({
  run,
  filter,
  onFilter,
}: Pick<RunQueriesProps, "run" | "filter" | "onFilter">) {
  const causes = missCauses(run.rerank);
  const most = Math.max(1, ...causes.map((cause) => run.missed_by_cause[cause] ?? 0));
  return (
    <ul
      aria-label="떨어진 곳"
      className="m-0 grid list-none gap-6 rounded-l border border-border bg-bg-raised p-4 wide:grid-cols-4"
    >
      {causes.map((cause) => {
        const found = run.missed_by_cause[cause] ?? 0;
        return (
          <li key={cause} className="flex min-w-0 flex-col gap-1">
            <div className="flex items-center justify-between gap-2 text-body">
              <button
                type="button"
                onClick={() => {
                  onFilter({ ...filter, missCause: cause });
                }}
                className="cursor-pointer text-left text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring"
              >
                {MISS_CAUSE_LABEL[cause]}
              </button>
              <span className="whitespace-nowrap font-mono text-mono">{`${count(found)}건`}</span>
            </div>
            <div aria-hidden="true" className="h-progress rounded-full bg-bg-active">
              <div
                className="h-full rounded-full bg-accent"
                style={{ width: `${String(Math.round((found / most) * 100))}%` }}
              />
            </div>
            <span className="text-small text-text-muted">
              {missCauseDescription(cause, run.rerank)}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

export function MissedQueries(props: RunQueriesProps) {
  const { run, filter, onFilter } = props;
  const total = missedTotal(run);
  return (
    <Section
      title="놓친 질의"
      total={total}
      note={`${STAGE_LABEL[finalStage(run.rerank)]} 위쪽 10개 안에 기대 근거가 없는 질의입니다. 칸의 순위는 기대 근거가 든 조각의 순위입니다.`}
    >
      <CauseSummary run={run} filter={filter} onFilter={onFilter} />
      <Filters run={run} filter={filter} onFilter={onFilter}>
        <SelectField
          label="떨어진 곳"
          hideLabel
          value={filter.missCause ?? ""}
          options={[
            { value: "", label: "모든 떨어진 곳" },
            ...missCauses(run.rerank).map((cause) => ({
              value: cause,
              label: MISS_CAUSE_LABEL[cause],
            })),
          ]}
          onChange={(value) => {
            onFilter({ ...filter, missCause: isMissCause(value) ? value : null });
          }}
        />
      </Filters>
      <Rows
        {...props}
        empty={total === 0 ? "놓친 질의가 없습니다." : "거른 조건에 맞는 질의가 없습니다."}
      >
        {(rows) => (
          <ScrollRegion label="놓친 질의 표">
            <table aria-label="놓친 질의" className="w-full border-collapse text-table">
              <thead>
                <tr className="border-b border-border bg-bg">
                  <th scope="col" className={`${HEAD} text-left`}>
                    질의
                  </th>
                  <RankHeads run={run} />
                  <th scope="col" className={`${HEAD} text-left`}>
                    떨어진 곳
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((query) => (
                  <tr key={query.id} className="border-b border-border last:border-b-0">
                    <td className={CELL}>
                      <QueryText
                        query={query}
                        href={runQueryAddress(run.id, query.id, { tab: "miss", filter })}
                      />
                    </td>
                    <RankCells query={query} stages={measuredStages(run.rerank)} />
                    <td className={`${CELL} whitespace-nowrap`}>
                      {query.miss_cause === null ? null : MISS_CAUSE_LABEL[query.miss_cause]}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollRegion>
        )}
      </Rows>
    </Section>
  );
}

const OUTCOMES = {
  found: { label: OUTCOME_LABEL.found, color: "text-success", icon: "check" },
  missed: { label: OUTCOME_LABEL.missed, color: "text-danger", icon: "x" },
  unevaluable: { label: OUTCOME_LABEL.unevaluable, color: "text-text-muted", icon: "circle-minus" },
} as const;

export function AllQueries(props: RunQueriesProps) {
  const { run, filter, onFilter } = props;
  return (
    <Section
      title="모든 질의"
      total={run.progress.total}
      note="칸의 순위는 기대 근거가 든 조각의 순위입니다. 찾은 질의도 놓친 질의와 같은 화면에서 단계마다의 조각을 볼 수 있습니다."
    >
      <Filters run={run} filter={filter} onFilter={onFilter}>
        <SelectField
          label="결과"
          hideLabel
          value={filter.outcome ?? ""}
          options={[
            { value: "", label: "모든 결과" },
            { value: "found", label: OUTCOMES.found.label },
            { value: "missed", label: OUTCOMES.missed.label },
            { value: "unevaluable", label: OUTCOMES.unevaluable.label },
          ]}
          onChange={(value) => {
            onFilter({ ...filter, outcome: isRunOutcome(value) ? value : null });
          }}
        />
      </Filters>
      <Rows
        {...props}
        empty={isFiltered(filter) ? "거른 조건에 맞는 질의가 없습니다." : "질의가 없습니다."}
      >
        {(rows) => (
          <ScrollRegion label="모든 질의 표">
            <table aria-label="모든 질의" className="w-full border-collapse text-table">
              <thead>
                <tr className="border-b border-border bg-bg">
                  <th scope="col" className={`${HEAD} text-left`}>
                    질의
                  </th>
                  <th scope="col" className={`${HEAD} text-left`}>
                    결과
                  </th>
                  <RankHeads run={run} />
                </tr>
              </thead>
              <tbody>
                {rows.map((query) => {
                  const outcome = OUTCOMES[query.outcome];
                  return (
                    <tr key={query.id} className="border-b border-border last:border-b-0">
                      <td className={CELL}>
                        <QueryText
                          query={query}
                          href={runQueryAddress(run.id, query.id, { tab: "all", filter })}
                        />
                      </td>
                      <td className={`${CELL} whitespace-nowrap`}>
                        <span className={`inline-flex items-center gap-1 ${outcome.color}`}>
                          <Icon name={outcome.icon} size="14" />
                          {outcome.label}
                        </span>
                      </td>
                      <RankCells query={query} stages={measuredStages(run.rerank)} />
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </ScrollRegion>
        )}
      </Rows>
    </Section>
  );
}

/** 맞지 않는 기대 근거마다 한 줄. 질의의 글은 첫 줄에 두고 나머지 줄에 걸친다. */
function UnevaluableRows({
  query,
  setId,
  knowledgeBase,
}: {
  readonly query: RunQuery;
  readonly setId: string;
  readonly knowledgeBase: string | null;
}) {
  const lines = query.evidence.filter((line) => line.problem !== null);
  return lines.map((line, index) => (
    <tr
      key={`${line.source}/${line.key}/${String(index)}`}
      className="border-b border-border last:border-b-0"
    >
      {index === 0 ? (
        <td rowSpan={lines.length} className={CELL}>
          {/* 링크를 눌러 넘어간 첫 그림에서 주소의 `query` 를 읽게 전체를 새로 불러온다(`Link` 를 쓰지 않는 까닭은
              `.scratch/eval-screen/probes/link-address/`). */}
          <a
            href={`/evaluations/sets/${setId}?query=${query.evaluation_query_id}`}
            className="block min-w-cell-min break-keep text-accent wrap-anywhere hover:text-text wide:min-w-cell-max"
          >
            {query.query}
          </a>
        </td>
      ) : null}
      <td className={CELL}>
        <div className="flex min-w-cell-min flex-col wide:min-w-cell-max">
          <span className="font-mono text-mono">{line.source}</span>
          {line.document_id === null ? (
            <span className="font-mono text-mono text-text-muted wrap-anywhere">{line.key}</span>
          ) : (
            <Link
              href={`/documents/${line.document_id}`}
              className="font-mono text-mono text-accent wrap-anywhere hover:text-text"
            >
              {line.key}
            </Link>
          )}
        </div>
      </td>
      <td className={CELL}>
        <span className="block min-w-cell-min break-keep">
          {line.problem === null ? null : problemSentence(line.problem, knowledgeBase)}
        </span>
      </td>
    </tr>
  ));
}

export function UnevaluableQueries({
  run,
  unevaluable,
  ...rest
}: RunQueriesProps & { readonly unevaluable: number }) {
  return (
    <Section
      title="평가할 수 없음"
      total={unevaluable}
      note="기대 근거가 지금 문서와 맞지 않아 지표에서 뺀 질의입니다. 평가 세트에서 기대 근거를 수정하거나 문서가 다시 들어오면 다음 평가부터 다시 셉니다."
    >
      <Rows {...rest} empty="평가할 수 없는 질의가 없습니다.">
        {(rows) => (
          <ScrollRegion label="평가할 수 없는 질의 표">
            <table aria-label="평가할 수 없는 질의" className="w-full border-collapse text-table">
              <thead>
                <tr className="border-b border-border bg-bg">
                  <th scope="col" className={`${HEAD} text-left`}>
                    질의
                  </th>
                  <th scope="col" className={`${HEAD} text-left`}>
                    기대 근거의 문서
                  </th>
                  <th scope="col" className={`${HEAD} text-left`}>
                    까닭
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((query) => (
                  <UnevaluableRows
                    key={query.id}
                    query={query}
                    setId={run.evaluation_set_id}
                    knowledgeBase={run.knowledge_base_name}
                  />
                ))}
              </tbody>
            </table>
          </ScrollRegion>
        )}
      </Rows>
      <Link
        href={`/evaluations/sets/${run.evaluation_set_id}`}
        className="self-start text-body text-accent hover:text-text"
      >
        평가 세트에서 수정하기
      </Link>
    </Section>
  );
}
