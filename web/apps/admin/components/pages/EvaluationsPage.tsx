"use client";

// 검색 평가의 첫 화면(`/evaluations`, eval-screen 명세 "화면", 그려 둔 보드 eval-sets, eval-empty). 지금은 "평가 세트" 탭만
// 있다. 평가 결과 탭과 평가를 돌리는 단추는 평가 결과 화면을 짓는 티켓이, CSV 단추는 CSV 를 짓는 티켓이 더한다. 읽기가
// 실패하면 마지막 값을 둔 채 알림을 보인다.

import { Button } from "@rag-engine/ui";
import { useState } from "react";
import { type EvaluationSetRow, PAGE_SIZE } from "../../api/evaluations";
import { count } from "../../format/time";
import { useEvaluationSets } from "../../hooks/queries/evaluations";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { Tabs, tabIdOf } from "../molecules/Tabs";
import { EvaluationSetsView } from "../organisms/EvaluationSetsView";
import { AdminScreen } from "./AdminScreen";
import { EvaluationSetCreate, EvaluationSetRemove } from "./EvaluationSetActions";

const DESCRIPTION =
  "평가 세트의 질의로 지식베이스를 검색해, 찾아야 할 문서를 얼마나 잘 찾는지 잽니다.";
const SETS_TAB = "sets";

/** 고른 탭을 주소의 질의 인자에 싣는다. */
function writeTabToAddress(tab: string): void {
  const url = new URL(location.href);
  url.searchParams.set("tab", tab);
  history.replaceState(history.state, "", url);
}

/** 지금 열려 있는 창. */
type Overlay =
  { readonly kind: "create" } | { readonly kind: "delete"; readonly set: EvaluationSetRow };

function Content() {
  const [pages, setPages] = useState(1);
  const sets = useEvaluationSets(pages);
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const close = (): void => {
    setOverlay(null);
  };
  const create = (): void => {
    setOverlay({ kind: "create" });
  };
  const total = sets.data?.total ?? 0;

  return (
    <>
      <ScreenHeader
        title="검색 평가"
        description={DESCRIPTION}
        action={
          total === 0 ? undefined : (
            <Button variant="primary" onClick={create}>
              평가 세트 생성
            </Button>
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
      {total === 0 ? null : (
        <Tabs
          label="검색 평가"
          tabs={[{ id: SETS_TAB, label: "평가 세트", count: count(total) }]}
          current={SETS_TAB}
          onSelect={writeTabToAddress}
        />
      )}
      <div
        {...(total === 0 ? {} : { role: "tabpanel", "aria-labelledby": tabIdOf(SETS_TAB) })}
        className="flex flex-col gap-3"
      >
        <EvaluationSetsView
          sets={sets.data?.rows ?? null}
          reading={sets.failure === null}
          hasMore={sets.data?.hasMore ?? false}
          loadingMore={sets.loadingMore}
          onMore={() => {
            setPages(Math.floor((sets.data?.rows.length ?? 0) / PAGE_SIZE) + 1);
          }}
          onCreate={create}
          onDelete={(set) => {
            setOverlay({ kind: "delete", set });
          }}
        />
      </div>
      {overlay?.kind === "create" ? <EvaluationSetCreate onClose={close} /> : null}
      {overlay?.kind === "delete" ? (
        <EvaluationSetRemove
          id={overlay.set.id}
          name={overlay.set.name}
          queryCount={overlay.set.query_count}
          onDeleted={() => {
            sets.refresh();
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
    <AdminScreen current="evaluations">
      <Content />
    </AdminScreen>
  );
}
