// 끝난 평가의 결과 본문(eval-screen 명세 "화면"의 "결과", 그려 둔 보드 run, run-m). 큰 숫자 다섯과 견준 문장 아래에 탭 다섯이
// 선다. 탭과 거르기는 쓰는 쪽이 주소에 싣고, 이 부품은 고른 값을 받아 그린다. "빠진 정답 후보" 탭은 뒤의 티켓이 더한다. 서버
// 요청은 모르고 처리기로 받는다.

import type { EvaluationRun, RunQueryFilter } from "../../api/evaluations/runs";
import { isResultTab, NO_RUN_FILTER, type ResultTab } from "../../format/evaluationResultAddress";
import { countedQueries, missedTotal } from "../../format/evaluationResults";
import { count } from "../../format/time";
import { Tabs, tabIdOf } from "../molecules/Tabs";
import { AllQueries, MissedQueries, UnevaluableQueries } from "./EvaluationRunQueries";
import type { RunQueriesProps } from "./EvaluationRunQueries";
import { EvaluationRunSettings } from "./EvaluationRunSettings";
import { EvaluationHeadline, EvaluationSummary, type MissedBy } from "./EvaluationSummary";

export type RunQueryRows = Pick<
  RunQueriesProps,
  "queries" | "reading" | "hasMore" | "loadingMore" | "moreFailure" | "onMore"
>;

interface EvaluationResultViewProps {
  readonly run: EvaluationRun;
  readonly tab: ResultTab;
  readonly filter: RunQueryFilter;
  /** 질의 목록 탭이 보이는 줄. 그 밖의 탭에서는 쓰지 않는다. */
  readonly rows: RunQueryRows;
  readonly onTab: (tab: ResultTab, filter: RunQueryFilter) => void;
}

/** 누른 "놓침" 수의 거르기. */
function missedFilter(by: MissedBy): RunQueryFilter {
  if ("style" in by) {
    return { ...NO_RUN_FILTER, style: by.style };
  }
  return "tag" in by ? { ...NO_RUN_FILTER, tag: by.tag } : { ...NO_RUN_FILTER, untagged: true };
}

export function EvaluationResultView({ run, tab, filter, rows, onTab }: EvaluationResultViewProps) {
  const missed = missedTotal(run);
  const unevaluable = run.progress.total - countedQueries(run);
  const lists = {
    run,
    filter,
    ...rows,
    onFilter: (next: RunQueryFilter) => {
      onTab(tab, next);
    },
  };
  return (
    <div className="flex flex-col gap-6">
      <EvaluationHeadline run={run} />
      <Tabs
        label="평가 결과"
        scroll
        tabs={[
          { id: "summary", label: "요약" },
          { id: "miss", label: "놓친 질의", count: count(missed) },
          { id: "unevaluable", label: "평가할 수 없음", count: count(unevaluable) },
          { id: "all", label: "모든 질의", count: count(run.progress.total) },
          { id: "settings", label: "그때의 설정" },
        ]}
        current={tab}
        onSelect={(next) => {
          // 고른 탭을 다시 누르면 거르기를 그대로 둔다.
          if (isResultTab(next) && next !== tab) {
            onTab(next, NO_RUN_FILTER);
          }
        }}
      />
      <div role="tabpanel" aria-labelledby={tabIdOf(tab)} className="flex flex-col gap-6">
        {tab === "summary" ? (
          <EvaluationSummary
            run={run}
            onShowMissed={(by) => {
              onTab("miss", missedFilter(by));
            }}
          />
        ) : tab === "miss" ? (
          <MissedQueries {...lists} />
        ) : tab === "unevaluable" ? (
          <UnevaluableQueries {...lists} unevaluable={unevaluable} />
        ) : tab === "all" ? (
          <AllQueries {...lists} />
        ) : (
          <EvaluationRunSettings run={run} />
        )}
      </div>
    </div>
  );
}
