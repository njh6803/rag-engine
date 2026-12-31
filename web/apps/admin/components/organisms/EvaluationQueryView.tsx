// 질의 하나의 화면의 "단계별", "조각별" 보기(eval-screen 명세 "화면"의 "결과", 그려 둔 보드 miss, miss-piece, miss-m,
// miss-m-piece, 티켓 15). 머리의 설명 문장, 떨어진 곳과 문체와 꼬리표와 기대 근거, 그 아래의 조각이다. 저장된 조각이 없으면 빈
// 표 대신 그렇게 적는다. 좁은 화면은 "보기" 단추를 사실 칸 아래에 두고 조각을 세로로 쌓는다. 서버 요청은 모르고 처리기로 받는다.

import Link from "next/link";
import type { ReactNode } from "react";
import type { EvaluationRun, RunQueryDetail } from "../../api/evaluations/runs";
import { pairHref } from "../../format/evaluationPairs";
import { OUTCOME_LABEL, querySentence } from "../../format/evaluationQueryResult";
import { MISS_CAUSE_LABEL } from "../../format/evaluationResults";
import { STYLE_LABEL } from "../../format/evaluations";
import { count, monthDayTime } from "../../format/time";
import type { QueryView } from "../../hooks/useQueryView";
import { PieceCards, PieceTable } from "./EvaluationQueryPieces";
import {
  ExpectedEvidence,
  LIST_LABEL,
  type QueryNav,
  QuerySteps,
  ViewButtons,
} from "./EvaluationQueryParts";
import { StageColumns, StageList } from "./EvaluationQueryStages";

const CRUMB = "text-accent hover:text-text";

interface EvaluationQueryViewProps {
  readonly run: EvaluationRun;
  readonly query: RunQueryDetail;
  readonly nav: QueryNav;
  readonly view: "stage" | "piece";
  /** 창이 넓은가. 좁으면 배치가 다르고 "목록 옆"을 고를 수 없다. */
  readonly wide: boolean;
  readonly onView: (view: QueryView) => void;
}

function Separator() {
  return (
    <span aria-hidden="true" className="text-text-muted">
      /
    </span>
  );
}

function Crumbs({ run, nav, wide }: Pick<EvaluationQueryViewProps, "run" | "nav" | "wide">) {
  const set = run.evaluation_set_name ?? "평가 세트";
  const base = run.knowledge_base_name ?? "지식베이스";
  return (
    <nav aria-label="경로" className="flex flex-wrap items-center gap-2 text-small">
      {wide ? (
        <>
          <Link href="/evaluations" className={CRUMB}>
            검색 평가
          </Link>
          <Separator />
          <Link
            href={pairHref(run.evaluation_set_id, run.knowledge_base_id)}
            className={`wrap-anywhere ${CRUMB}`}
          >{`${set}, ${base}`}</Link>
          <Separator />
        </>
      ) : null}
      <Link href={`/evaluations/runs/${run.id}`} className={CRUMB}>
        {monthDayTime(run.requested_at)}
      </Link>
      <Separator />
      {/* 거르기를 주소에 싣고 돌아가므로 전체를 새로 불러온다. */}
      <a href={nav.listHref} className={CRUMB}>
        {LIST_LABEL[nav.tab]}
      </a>
      {nav.position === null || nav.total === null ? null : (
        <>
          <Separator />
          <span aria-current="page" className="text-text-muted">
            {`${count(nav.position + 1)} / ${count(nav.total)}`}
          </span>
        </>
      )}
    </nav>
  );
}

function Fact({ term, children }: { readonly term: string; readonly children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1 border-border px-4 py-3 wide:border-r wide:last:border-r-0">
      <dt className="text-small text-text-muted">{term}</dt>
      <dd className="m-0 wrap-anywhere">{children}</dd>
    </div>
  );
}

function Facts({ run, query, wide }: Pick<EvaluationQueryViewProps, "run" | "query" | "wide">) {
  return (
    <dl className="m-0 flex flex-col rounded-l border border-border bg-bg-raised text-body wide:flex-row wide:flex-wrap">
      {query.miss_cause === null ? (
        <Fact term="결과">{OUTCOME_LABEL[query.outcome]}</Fact>
      ) : (
        <Fact term="떨어진 곳">
          <span className="font-medium">{MISS_CAUSE_LABEL[query.miss_cause]}</span>
        </Fact>
      )}
      <Fact term="문체">{STYLE_LABEL[query.style]}</Fact>
      <Fact term="꼬리표">{query.tags.length === 0 ? "없음" : query.tags.join(", ")}</Fact>
      <Fact term="기대 근거">
        <ExpectedEvidence
          query={query}
          knowledgeBase={run.knowledge_base_name}
          shape={wide ? "both" : "kind"}
        />
      </Fact>
    </dl>
  );
}

function Hits({ run, query, view, wide }: Omit<EvaluationQueryViewProps, "nav" | "onView">) {
  if (query.hits.length === 0) {
    return (
      <p className="m-0 rounded-l border border-border bg-bg-raised p-4 text-body text-text-muted">
        저장된 조각이 없습니다
      </p>
    );
  }
  const shared = { query, hits: query.hits, rerank: run.rerank };
  if (view === "stage") {
    return wide ? <StageColumns {...shared} /> : <StageList {...shared} />;
  }
  return wide ? <PieceTable {...shared} /> : <PieceCards {...shared} />;
}

export function EvaluationQueryView(props: EvaluationQueryViewProps) {
  const { run, query, nav, view, wide, onView } = props;
  const buttons = <ViewButtons view={view} wide={wide} onView={onView} />;
  return (
    <>
      <Crumbs run={run} nav={nav} wide={wide} />
      <header className="flex flex-col items-start gap-3 wide:flex-row wide:justify-between wide:gap-4">
        <div className="flex min-w-0 flex-col gap-2">
          <h1 className="text-title wrap-anywhere">{query.query}</h1>
          <p className="text-body text-text-muted">{querySentence(query, run.rerank)}</p>
        </div>
        {wide ? (
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            {buttons}
            <QuerySteps nav={nav} />
          </div>
        ) : null}
      </header>
      {wide ? null : <QuerySteps nav={nav} />}
      <Facts run={run} query={query} wide={wide} />
      {wide ? null : buttons}
      {/* 보기나 질의를 바꾸면 고른 조각과 펼친 줄을 처음부터 다시 정한다. */}
      <Hits key={`${query.id}-${view}`} run={run} query={query} view={view} wide={wide} />
    </>
  );
}
