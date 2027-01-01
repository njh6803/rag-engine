// 끝난 평가의 "요약" 탭(eval-screen 명세 "화면"의 "결과", 그려 둔 보드 run, run-m, judged). 큰 숫자 다섯, 판정이 끝났으면 참고
// 숫자 둘, 단계마다·문체마다·꼬리표마다의 표, "지표의 뜻", 문서만 적은 기대 근거의 알림이다. 숫자는 마지막 단계의 값이고, 화살표는 기준 실행과 함께 든 질의로 견준
// 차이다. 좁은 폭에서는 같은 표를 CSS 로 세로로 쌓고, 표의 뜻이 CSS 에 흔들리지 않게 역할(role)을 적는다. 서버 요청은 모르고
// 처리기로 받는다.

import { Alert } from "@rag-engine/ui";
import { useId, useState, type ReactNode } from "react";
import type { EvaluationRun, StageMetrics } from "../../api/evaluations/runs";
import {
  agreementText,
  JUDGED_RANKS,
  relevantText,
  type ReferenceNumber,
} from "../../format/evaluationJudgments";
import { STYLE_LABEL } from "../../format/evaluations";
import { compareHref } from "../../format/evaluationPairs";
import {
  comparisonNote,
  countedQueries,
  finalStage,
  missedCount,
  missedTotal,
  STAGE_LABEL,
  STAGES,
  type Stage,
} from "../../format/evaluationResults";
import { count } from "../../format/time";
import { Delta } from "../molecules/Delta";
import { ScrollRegion } from "../molecules/ScrollRegion";

/** 놓친 질의의 수를 눌러 거를 것. */
export type MissedBy =
  | { readonly style: "sentence" | "keyword" }
  | { readonly tag: string }
  | { readonly untagged: true };

interface EvaluationSummaryProps {
  readonly run: EvaluationRun;
  readonly onShowMissed: (by: MissedBy) => void;
}

const BOX = "rounded-l border border-border bg-bg-raised";
const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "wide:table-cell wide:h-row wide:px-3 wide:py-1 wide:align-middle";
const LABEL = "text-small text-text-muted wide:hidden";

function BigNumber({
  label,
  value,
  delta,
  note,
}: {
  readonly label: string;
  readonly value: string;
  readonly delta?: number | undefined;
  readonly note: string;
}) {
  return (
    <div className={`${BOX} flex min-w-cell-min flex-1 flex-col gap-1 p-4`}>
      <span className="text-small text-text-muted">{label}</span>
      <span className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-title">{value}</span>
        {delta === undefined ? null : <Delta delta={delta} />}
      </span>
      <span className="text-small text-text-muted">{note}</span>
    </div>
  );
}

function Numbers({ run }: { readonly run: EvaluationRun }) {
  const stage = finalStage(run.rerank);
  const metrics = run.metrics?.stages[stage];
  const delta = run.baseline_comparison?.stages[stage];
  const counted = countedQueries(run);
  const missed = missedTotal(run);
  const shown = (value: number | undefined): string =>
    value === undefined ? "-" : value.toFixed(3);
  return (
    <section aria-label="요약 숫자" className="flex flex-wrap gap-3">
      <BigNumber
        label="적중률@5"
        value={shown(metrics?.hit_at_5)}
        delta={delta?.hit_at_5}
        note={
          metrics === undefined
            ? "계산한 질의가 없습니다"
            : `질의 ${count(counted)}건 가운데 ${count(Math.round(counted * metrics.hit_at_5))}건`
        }
      />
      <BigNumber
        label="MRR"
        value={shown(metrics?.mrr)}
        delta={delta?.mrr}
        note="첫 기대 근거의 위치"
      />
      <BigNumber
        label="nDCG@10"
        value={shown(metrics?.ndcg_at_10)}
        delta={delta?.ndcg_at_10}
        note="기대 근거가 위에 모인 정도"
      />
      <BigNumber label="놓친 질의" value={`${count(missed)}건`} note="위쪽 10개 안에 없음" />
      <BigNumber
        label="평가할 수 없음"
        value={`${count(run.progress.total - counted)}건`}
        note="지표에서 뺀 질의"
      />
    </section>
  );
}

const COLUMNS = [
  { key: "hit_at_1", label: "적중률@1", more: true },
  { key: "hit_at_5", label: "적중률@5", more: false },
  { key: "hit_at_10", label: "적중률@10", more: true },
  { key: "mrr", label: "MRR", more: false },
  { key: "recall", label: "재현율@10", more: true },
  { key: "ndcg_at_10", label: "nDCG@10", more: false },
  { key: "expected_document_ratio_at_10", label: "정답 문서 비율@10", more: true },
] as const;

/** 단계 한 줄. 좁은 폭에서는 적중률@5, MRR, nDCG@10 만 먼저 보이고 나머지는 눌러서 편다. */
function StageRow({
  stage,
  metrics,
  delta,
  final,
}: {
  readonly stage: Stage;
  readonly metrics: StageMetrics;
  readonly delta: number | undefined;
  readonly final: boolean;
}) {
  const [open, setOpen] = useState(false);
  const selected = final ? "bg-bg-selected" : "";
  return (
    <tr
      role="row"
      className={`flex flex-col border-b border-border px-4 py-3 last:border-b-0 wide:table-row wide:p-0 ${selected}`}
    >
      <th role="rowheader" scope="row" className={`py-1 text-left font-regular ${CELL}`}>
        <span className={final ? "font-semibold" : "font-medium wide:font-regular"}>
          {STAGE_LABEL[stage]}
        </span>{" "}
        {final ? <span className="text-small text-text-muted">마지막 단계</span> : null}
        {stage === "min_score" ? <span className="text-small text-text-muted">참고</span> : null}
      </th>
      {COLUMNS.map(({ key, label, more }) => (
        <td
          key={key}
          role="cell"
          className={`${more ? (open ? "order-3 flex" : "hidden") : "order-1 flex"} items-center justify-between gap-2 py-1 wide:text-right ${CELL}`}
        >
          <span className={LABEL}>{label}</span>
          <span className="inline-flex items-center justify-end gap-2 whitespace-nowrap">
            {key === "hit_at_5" && delta !== undefined ? <Delta delta={delta} /> : null}
            <span
              className={
                key === "hit_at_5" ? "font-mono text-mono font-medium" : "font-mono text-mono"
              }
            >
              {metrics[key].toFixed(3)}
            </span>
          </span>
        </td>
      ))}
      <td role="cell" className="order-2 py-1 wide:hidden">
        <button
          type="button"
          aria-expanded={open}
          aria-label={`${STAGE_LABEL[stage]}의 나머지 지표`}
          onClick={() => {
            setOpen((current) => !current);
          }}
          className="cursor-pointer text-small text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring"
        >
          나머지 지표
        </button>
      </td>
    </tr>
  );
}

const MEANINGS = [
  { term: "적중률@5", text: "위쪽 5개 안에 기대 근거가 하나라도 든 질의의 비율입니다." },
  {
    term: "MRR",
    text: "첫 기대 근거가 위에 올수록 1에 가까워집니다. 1위면 1, 2위면 0.5입니다.",
  },
  {
    term: "재현율@10",
    text: "질의마다 적어 둔 기대 근거 가운데 위쪽 10개가 찾은 비율을 평균한 값입니다.",
  },
  {
    term: "nDCG@10",
    text: "기대 근거가 모두 맨 위쪽에 모이면 1이고, 아래로 흩어질수록 낮아집니다. 같은 기대 근거가 든 조각이 여럿이면 가장 위의 것만 셉니다.",
  },
  {
    term: "정답 문서 비율@10",
    text: "위쪽 10개 가운데 기대 근거의 문서에서 나온 조각의 비율입니다. 같은 문서의 조각이 위에 많이 모일수록 큽니다. 문서가 짧아 조각이 적으면 다 찾아도 값이 작으니, 같은 평가 세트의 실행끼리 견주는 데 씁니다.",
  },
] as const;

function Heading({ id, children }: { readonly id: string; readonly children: ReactNode }) {
  return (
    <h2 id={id} className="text-body font-semibold">
      {children}
    </h2>
  );
}

function StageTable({ run }: { readonly run: EvaluationRun }) {
  const id = useId();
  const stages = run.metrics?.stages ?? {};
  const last = finalStage(run.rerank);
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <Heading id={id}>단계마다</Heading>
        <p className="text-small text-text-muted">
          검색은 벡터와 키워드로 후보를 찾아 합친 뒤 리랭크합니다. 어느 단계에서 나아지고 나빠지는지
          봅니다.
        </p>
      </div>
      <ScrollRegion label="단계 표">
        <table
          role="table"
          aria-label="단계마다의 지표"
          className="block w-full border-collapse text-table wide:table"
        >
          <thead
            role="rowgroup"
            className="hidden border-b border-border bg-bg wide:table-header-group"
          >
            <tr role="row">
              <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
                단계
              </th>
              {COLUMNS.map(({ key, label }) => (
                <th key={key} role="columnheader" scope="col" className={`${HEAD} text-right`}>
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody role="rowgroup" className="block wide:table-row-group">
            {STAGES.map((stage) => {
              const metrics = stages[stage];
              return metrics === undefined ? null : (
                <StageRow
                  key={stage}
                  stage={stage}
                  metrics={metrics}
                  delta={run.baseline_comparison?.stages[stage]?.hit_at_5}
                  final={stage === last}
                />
              );
            })}
          </tbody>
        </table>
      </ScrollRegion>
      <dl aria-label="지표의 뜻" className="m-0 grid gap-x-6 gap-y-2 text-small wide:grid-cols-2">
        {MEANINGS.map(({ term, text }) => (
          <div key={term} className="flex min-w-0 flex-col wide:flex-row wide:gap-3">
            <dt className="shrink-0 font-medium">{term}</dt>
            <dd className="m-0 min-w-0 text-text-muted">{text}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

interface GroupRow {
  readonly name: string;
  readonly metrics: StageMetrics;
  readonly by: MissedBy;
}

/** 문체나 꼬리표마다의 표. 좁은 폭에서는 이름, 질의 수, 적중률@5 만 보인다. */
function GroupTable({
  title,
  column,
  rows,
  onShowMissed,
}: {
  readonly title: string;
  readonly column: string;
  readonly rows: readonly GroupRow[];
  readonly onShowMissed: (by: MissedBy) => void;
}) {
  const id = useId();
  const wideCell = "hidden wide:table-cell wide:h-row wide:px-3 wide:text-right";
  return (
    <section aria-labelledby={id} className="flex min-w-0 flex-1 flex-col gap-3">
      <Heading id={id}>
        {title}
        <span className="wide:hidden"> 적중률@5</span>
      </Heading>
      <div className={`${BOX} overflow-x-auto`}>
        <table
          role="table"
          aria-label={`${title}의 지표`}
          className="block w-full border-collapse text-table wide:table"
        >
          <thead
            role="rowgroup"
            className="hidden border-b border-border bg-bg wide:table-header-group"
          >
            <tr role="row">
              <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
                {column}
              </th>
              {["질의", "적중률@5", "MRR", "nDCG@10", "놓침"].map((label) => (
                <th key={label} role="columnheader" scope="col" className={`${HEAD} text-right`}>
                  {label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody role="rowgroup" className="block wide:table-row-group">
            {rows.map(({ name, metrics, by }) => {
              const missed = missedCount(metrics);
              return (
                <tr
                  key={name}
                  role="row"
                  className="flex items-center justify-between gap-3 border-b border-border px-4 py-2 last:border-b-0 wide:table-row wide:p-0"
                >
                  <th
                    role="rowheader"
                    scope="row"
                    className="min-w-0 flex-1 text-left font-regular wrap-anywhere wide:table-cell wide:h-row wide:px-3"
                  >
                    {name}
                  </th>
                  <td
                    role="cell"
                    className="font-mono text-mono text-text-muted wide:table-cell wide:h-row wide:px-3 wide:text-right wide:text-text"
                  >
                    {count(metrics.queries)}
                    <span className="wide:hidden">건</span>
                  </td>
                  <td
                    role="cell"
                    className="font-mono text-mono wide:table-cell wide:h-row wide:px-3 wide:text-right"
                  >
                    {metrics.hit_at_5.toFixed(3)}
                  </td>
                  <td role="cell" className={`font-mono text-mono ${wideCell}`}>
                    {metrics.mrr.toFixed(3)}
                  </td>
                  <td role="cell" className={`font-mono text-mono ${wideCell}`}>
                    {metrics.ndcg_at_10.toFixed(3)}
                  </td>
                  <td role="cell" className={wideCell}>
                    {missed === 0 ? (
                      <span className="text-text-muted">없음</span>
                    ) : (
                      <button
                        type="button"
                        onClick={() => {
                          onShowMissed(by);
                        }}
                        className="cursor-pointer font-mono text-mono text-accent hover:text-text focus-visible:outline-2 focus-visible:outline-focus-ring"
                      >
                        <span className="sr-only">{`${name}의 놓친 질의 `}</span>
                        {count(missed)}
                        <span className="sr-only">건 보기</span>
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function groupRows(run: EvaluationRun): {
  readonly styles: readonly GroupRow[];
  readonly tags: readonly GroupRow[];
} {
  const stage = finalStage(run.rerank);
  const metrics = run.metrics;
  if (metrics === null) {
    return { styles: [], tags: [] };
  }
  const styles = (["sentence", "keyword"] as const).flatMap((style) => {
    const found = metrics.styles[style]?.[stage];
    return found === undefined ? [] : [{ name: STYLE_LABEL[style], metrics: found, by: { style } }];
  });
  const tagged = Object.entries(metrics.tags)
    .flatMap(([tag, stages]) => {
      const found = stages[stage];
      return found === undefined ? [] : [{ name: tag, metrics: found, by: { tag } }];
    })
    .sort((a, b) => b.metrics.queries - a.metrics.queries || a.name.localeCompare(b.name, "ko"));
  const untagged = metrics.untagged[stage];
  return {
    styles,
    tags:
      untagged === undefined
        ? tagged
        : [...tagged, { name: "꼬리표 없음", metrics: untagged, by: { untagged: true } as const }],
  };
}

/** 참고 숫자 하나. 값이 없으면 숫자의 자리에 까닭을 적는다. */
function ReferenceBox({
  label,
  number,
  note,
}: {
  readonly label: string;
  readonly number: ReferenceNumber;
  readonly note: string;
}) {
  return (
    <div className={`${BOX} flex min-w-cell-min flex-1 flex-col gap-1 p-4`}>
      <span className="text-small text-text-muted">{label}</span>
      {number.value === null ? (
        <span className="text-body">{number.reason}</span>
      ) : (
        <span className="font-mono text-title">{number.value}</span>
      )}
      <span className="text-small text-text-muted">{note}</span>
    </div>
  );
}

/** 판정이 끝난 실행의 참고 숫자 둘과 빠진 정답 후보의 수. 지표는 판정으로 바뀌지 않는다. */
function Judged({ run }: { readonly run: EvaluationRun }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <Heading id={id}>LLM 관련성 판정</Heading>
        <p className="text-small text-text-muted">{`${STAGE_LABEL[finalStage(run.rerank)]} 위쪽 ${String(JUDGED_RANKS)}개 조각이 질의와 관련 있는지 LLM이 본 결과입니다. 참고용 숫자이고 위의 지표에는 들지 않습니다.`}</p>
      </div>
      <div className="flex flex-wrap gap-3">
        <ReferenceBox
          label="관련 있다고 본 비율"
          number={relevantText(run.judgment)}
          note="위쪽 10개 가운데 관련 있는 조각"
        />
        <ReferenceBox
          label="기대 근거와 같은 판단"
          number={agreementText(run.judgment)}
          note="기대 근거가 든 조각을 LLM도 관련 있다고 봄"
        />
        <ReferenceBox
          label="빠진 정답 후보"
          number={{ value: `${count(run.judgment.candidate_count ?? 0)}건`, reason: null }}
          note="기대 근거에 없는데 관련 있다고 봄"
        />
      </div>
    </section>
  );
}

export function EvaluationSummary({ run, onShowMissed }: EvaluationSummaryProps) {
  const { styles, tags } = groupRows(run);
  const documentOnly = run.document_only_evidence_count;
  return (
    <div className="flex flex-col gap-6">
      {run.judgment.status === "completed" ? <Judged run={run} /> : null}
      <StageTable run={run} />
      <div className="flex flex-col gap-6 wide:flex-row wide:flex-wrap wide:items-start">
        <GroupTable title="문체마다" column="문체" rows={styles} onShowMissed={onShowMissed} />
        <GroupTable title="꼬리표마다" column="꼬리표" rows={tags} onShowMissed={onShowMissed} />
      </div>
      {documentOnly === 0 ? null : (
        <Alert tone="info" title="문서만 적은 기대 근거가 섞여 있습니다">
          {`기대 근거 가운데 ${count(documentOnly)}건은 문서만 적혀 있습니다. 그 문서의 조각이면 어느 것이든 맞은 것으로 세므로 지표가 실제보다 높게 나올 수 있습니다. `}
          {/* 다음 화면이 첫 그림에서 주소의 `kind` 를 읽게 전체를 새로 불러온다(`Link` 를 쓰지 않는 까닭은
              `.scratch/eval-screen/probes/link-address/`). */}
          <a
            href={`/evaluations/sets/${run.evaluation_set_id}?kind=document`}
            className="text-accent underline hover:text-text"
          >
            문서만 적은 질의 보기
          </a>
        </Alert>
      )}
    </div>
  );
}

/** 큰 숫자와 그 아래의 견준 문장. 탭을 바꿔도 남는다. */
export function EvaluationHeadline({ run }: { readonly run: EvaluationRun }) {
  return (
    <div className="flex flex-col gap-3">
      <Numbers run={run} />
      <p className="text-small text-text-muted">
        {comparisonNote(run).join(" ")}
        {run.is_baseline || run.baseline_comparison === null ? null : (
          <>
            {" "}
            {/* 비교 화면은 주소를 첫 그림에서 읽으므로 전체를 새로 불러온다. */}
            <a
              href={compareHref(run.baseline_comparison.baseline_run_id, run.id)}
              className="text-accent underline hover:text-text"
            >
              기준 실행과 나란히 비교
            </a>
          </>
        )}
      </p>
    </div>
  );
}
