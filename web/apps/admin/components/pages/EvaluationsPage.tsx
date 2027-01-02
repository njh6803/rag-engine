"use client";

// 검색 평가의 첫 화면(`/evaluations`, eval-screen 명세 "화면", 그려 둔 보드 eval, eval-m, eval-sets, eval-empty). "평가 결과"
// 탭이 먼저 보이고 `?tab=sets` 면 "평가 세트" 탭이다. 평가 결과 탭에는 "평가 시작"이, 평가 세트 탭에는 CSV 올리기와 세트
// 생성이 선다. 평가 세트가 하나도 없으면 탭 없이 안내만 선다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다. 평가 결과
// 탭의 표 위에는 일정으로 돈 평가의 떨어짐과 실패("확인 필요")가 선다.

import { Button } from "@rag-engine/ui";
import { useState } from "react";
import type { EvaluationSetRow } from "../../api/evaluations";
import { describeFailure } from "../../api/failure";
import { goTo } from "../../api/session";
import { useCurrentUrl } from "../../hooks/useCurrentUrl";
import { count } from "../../format/time";
import { useEvaluationSets } from "../../hooks/queries/evaluations";
import { useEvaluationAttention } from "../../hooks/queries/evaluations/attention";
import { useBaselineSetting } from "../../hooks/queries/evaluations/results";
import { useEvaluationPairs } from "../../hooks/queries/evaluations/runs";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { EvaluationAttentionBox } from "../organisms/EvaluationAttentionBox";
import { EvaluationBaselineDialog } from "../organisms/EvaluationBaselineDialog";
import { EvaluationResultsView } from "../organisms/EvaluationResultsView";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { Tabs, tabIdOf } from "../molecules/Tabs";
import { EvaluationSetsView } from "../organisms/EvaluationSetsView";
import { AdminScreen } from "./AdminScreen";
import { EvaluationCsvUpload, type CsvDestination } from "./EvaluationCsvActions";
import { EvaluationSetCreate, EvaluationSetRemove } from "./EvaluationSetActions";
import { EvaluationStart, type StartPreset } from "./EvaluationStart";

const DESCRIPTION =
  "평가 세트의 질의로 지식베이스를 검색해, 찾아야 할 문서를 얼마나 잘 찾는지 잽니다.";
const RESULTS_TAB = "results";
const SETS_TAB = "sets";

/** 고른 탭을 주소의 질의 인자에 싣는다. */
function writeTabToAddress(tab: string): void {
  const url = new URL(location.href);
  url.searchParams.set("tab", tab);
  history.replaceState(history.state, "", url);
}

/** 지금 열려 있는 창. */
type Overlay =
  | { readonly kind: "create" }
  /** `set` 은 다시 올릴 세트의 줄이고 새 세트면 null 이다. */
  | { readonly kind: "upload"; readonly set: EvaluationSetRow | null }
  | { readonly kind: "delete"; readonly set: EvaluationSetRow }
  | { readonly kind: "start"; readonly preset?: StartPreset };

/** 올릴 곳. 창을 연 뒤에 목록을 다시 읽었으면 새 이름과 질의 수를 쓴다. */
function destinationOf(
  opened: EvaluationSetRow | null,
  rows: readonly EvaluationSetRow[],
): CsvDestination {
  if (opened === null) {
    return { kind: "new" };
  }
  const set = rows.find((row) => row.id === opened.id) ?? opened;
  return { kind: "again", id: set.id, name: set.name, queryCount: set.query_count };
}

function Content() {
  const sets = useEvaluationSets();
  const address = useCurrentUrl();
  const [chosenTab, setChosenTab] = useState<string | null>(null);
  const tab = chosenTab ?? address?.searchParams.get("tab") ?? RESULTS_TAB;
  const results = tab !== SETS_TAB;
  const pairs = useEvaluationPairs(results && (sets.data?.total ?? 0) > 0);
  // 실패해도 다시 읽는다. 그사이 실행이 삭제됐으면 그 줄이 바로 내려간다.
  const attention = useEvaluationAttention();
  const reread = (): void => {
    pairs.refresh();
    attention.refresh();
  };
  const baseline = useBaselineSetting(reread, reread);
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const close = (): void => {
    setOverlay(null);
  };
  const create = (): void => {
    setOverlay({ kind: "create" });
  };
  const upload = (): void => {
    setOverlay({ kind: "upload", set: null });
  };
  const total = sets.data?.total ?? 0;
  const start = (preset?: StartPreset): void => {
    setOverlay(preset === undefined ? { kind: "start" } : { kind: "start", preset });
  };
  // 읽어 둔 목록에는 기준이 없어도 그사이 다른 운영자가 정했을 수 있어, 훅이 짝을 다시 읽어 되물을지 정한다.
  const setBaseline = (runId: string): void => {
    const pair = pairs.data?.find((line) => line.latest_run?.run_id === runId);
    const latest = pair?.latest_run;
    if (pair === undefined || latest === null || latest === undefined) {
      return;
    }
    baseline.choose({
      runId,
      setId: pair.evaluation_set_id,
      knowledgeBaseId: pair.knowledge_base_id,
      startedAt: latest.started_at ?? latest.finished_at ?? "",
    });
  };

  return (
    <>
      <ScreenHeader
        title="검색 평가"
        description={DESCRIPTION}
        action={
          total === 0 ? undefined : results ? (
            <Button
              variant="primary"
              onClick={() => {
                start();
              }}
            >
              평가 시작
            </Button>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" onClick={upload}>
                CSV 올리기
              </Button>
              <Button variant="primary" onClick={create}>
                평가 세트 생성
              </Button>
            </div>
          )
        }
      />
      {sets.failure === null ? null : (
        <ReadFailureAlert
          since={sets.failure.since}
          readAt={sets.readAt}
          error={sets.failure.error}
        />
      )}
      {!results || pairs.failure === null ? null : (
        <ReadFailureAlert
          since={pairs.failure.since}
          readAt={pairs.readAt}
          error={pairs.failure.error}
        />
      )}
      {!results || attention.failure === null ? null : (
        <ReadFailureAlert
          since={attention.failure.since}
          readAt={attention.readAt}
          error={attention.failure.error}
        />
      )}
      {baseline.failure === null || baseline.question !== null ? null : (
        <FailureAlert
          title="기준 실행을 정하지 못했습니다"
          {...describeFailure(baseline.failure)}
        />
      )}
      {total === 0 ? null : (
        <Tabs
          label="검색 평가"
          tabs={[
            { id: RESULTS_TAB, label: "평가 결과" },
            { id: SETS_TAB, label: "평가 세트", count: count(total) },
          ]}
          current={results ? RESULTS_TAB : SETS_TAB}
          onSelect={(next) => {
            writeTabToAddress(next);
            setChosenTab(next);
          }}
        />
      )}
      <div
        {...(total === 0
          ? {}
          : { role: "tabpanel", "aria-labelledby": tabIdOf(results ? RESULTS_TAB : SETS_TAB) })}
        className="flex flex-col gap-3"
      >
        {results && total > 0 ? <EvaluationAttentionBox items={attention.data ?? []} /> : null}
        {results && total > 0 ? (
          <EvaluationResultsView
            failures={attention.data ?? []}
            pairs={pairs.data ?? null}
            reading={pairs.failure === null}
            pending={baseline.pending}
            onSetBaseline={setBaseline}
          />
        ) : (
          <EvaluationSetsView
            sets={sets.data?.rows ?? null}
            reading={sets.failure === null}
            hasMore={sets.data?.hasMore ?? false}
            loadingMore={sets.loadingMore}
            moreFailure={sets.moreFailure}
            onMore={sets.loadMore}
            onCreate={create}
            onUpload={upload}
            onUploadAgain={(set) => {
              setOverlay({ kind: "upload", set });
            }}
            onDelete={(set) => {
              setOverlay({ kind: "delete", set });
            }}
            onStart={(set) => {
              start({ setId: set.id });
            }}
          />
        )}
      </div>
      {baseline.question === null ? null : (
        <EvaluationBaselineDialog
          from={baseline.question.from}
          to={baseline.question.startedAt}
          pending={baseline.pending}
          failure={baseline.failure}
          onConfirm={baseline.confirm}
          onClose={baseline.dismiss}
        />
      )}
      {overlay?.kind === "create" ? <EvaluationSetCreate onClose={close} /> : null}
      {overlay?.kind === "start" ? (
        <EvaluationStart preset={overlay.preset} onClose={close} />
      ) : null}
      {overlay?.kind === "upload" ? (
        <EvaluationCsvUpload
          destination={destinationOf(overlay.set, sets.data?.rows ?? [])}
          onClose={close}
          onDone={(setId) => {
            // 새 세트면 그 세트의 화면으로 간다. 있는 세트에 올렸으면 목록에 남아 다시 읽는다.
            if (overlay.set === null) {
              goTo(`/evaluations/sets/${setId}`);
              return;
            }
            sets.refresh();
            close();
          }}
          onShowNeedsCheck={(setId) => {
            goTo(`/evaluations/sets/${setId}?needs_check=true`);
          }}
          onUncertain={sets.refresh}
        />
      ) : null}
      {overlay?.kind === "delete" ? (
        <EvaluationSetRemove
          id={overlay.set.id}
          name={overlay.set.name}
          queryCount={overlay.set.query_count}
          onGone={sets.refresh}
          onDeleted={() => {
            sets.refresh();
            attention.refresh();
            close();
          }}
          onClose={close}
        />
      ) : null}
    </>
  );
}

export function EvaluationsPage() {
  return (
    <AdminScreen current="evaluations" attention="watch">
      <Content />
    </AdminScreen>
  );
}
