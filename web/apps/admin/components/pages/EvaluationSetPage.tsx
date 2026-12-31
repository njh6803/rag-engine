"use client";

// 평가 세트 하나의 화면(`/evaluations/sets/{id}`, eval-screen 명세 "화면"의 "평가 세트", 그려 둔 보드 set, set-query,
// set-delete, set-csv-again). 세트와 질의를 30초마다 읽는다. 거르기는 주소의 질의 인자에 실어, 새로 고쳐도 같은 화면이 나온다.
// 주소에 `query` 가 있으면(평가 결과의 질의에서 왔다) 그 질의의 수정 창을 열고, 창을 닫거나 다른 창을 열면 주소에서 지운다.

import { Button } from "@rag-engine/ui";
import { useState } from "react";
import type { EvaluationQuery, QueryFilter } from "../../api/evaluations";
import { describeFailure, RequestFailure } from "../../api/failure";
import { goTo } from "../../api/session";
import { filterFrom, filterParams, NO_FILTER } from "../../format/evaluations";
import { isUuidShape } from "../../format/groups";
import {
  useEvaluationQueries,
  useEvaluationSet,
  useLinkedQuery,
} from "../../hooks/queries/evaluations";
import { useEvaluationPairs } from "../../hooks/queries/evaluations/runs";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { EvaluationQueries } from "../organisms/EvaluationQueries";
import { EvaluationSetNotFound } from "../organisms/EvaluationSetNotFound";
import { EvaluationSetOverview } from "../organisms/EvaluationSetOverview";
import { AdminScreen } from "./AdminScreen";
import { EvaluationCsvUpload } from "./EvaluationCsvActions";
import { EvaluationQueryEditor, EvaluationQueryRemove } from "./EvaluationQueryActions";
import { EvaluationSetRemove, EvaluationSetRename } from "./EvaluationSetActions";
import { EvaluationStart } from "./EvaluationStart";

/** 거르기를 주소의 질의 인자에 싣는다. */
function writeFilterToAddress(filter: QueryFilter): void {
  const url = new URL(location.href);
  filterParams(url.searchParams, filter);
  history.replaceState(history.state, "", url);
}

/** 주소가 가리키는 질의의 UUID. 없거나 모양이 아니면 null 이다. */
function linkedQueryOf(url: URL): string | null {
  const id = url.searchParams.get("query");
  return id !== null && isUuidShape(id) ? id : null;
}

/** 지금 열려 있는 창. */
type Overlay =
  | { readonly kind: "rename" }
  | { readonly kind: "start" }
  | { readonly kind: "upload" }
  | { readonly kind: "delete-set" }
  | { readonly kind: "add-query" }
  | { readonly kind: "edit-query"; readonly query: EvaluationQuery }
  | { readonly kind: "delete-query"; readonly query: EvaluationQuery };

/** 주소의 질의를 읽지 못했다는 알림. 세트에 없는 것이 아니면 다시 읽을 수 있다(이 읽기는 스스로 되풀이하지 않는다). */
function LinkedQueryFailure({
  error,
  onRetry,
}: {
  readonly error: unknown;
  readonly onRetry: () => void;
}) {
  const failure = describeFailure(error);
  if (error instanceof RequestFailure && error.problem?.code === "evaluation_query_not_found") {
    return <FailureAlert title="그 질의를 평가 세트에서 찾지 못했습니다" {...failure} />;
  }
  return (
    <FailureAlert title="그 질의를 읽지 못했습니다" {...failure}>
      <div className="pt-2">
        <Button variant="secondary" onClick={onRetry}>
          다시 읽기
        </Button>
      </div>
    </FailureAlert>
  );
}

function Content({ id }: { readonly id: string }) {
  const set = useEvaluationSet(id);
  const [filter, setFilter] = useState(() => filterFrom(new URL(location.href)));
  const queries = useEvaluationQueries(id, filter);
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const [linkedId, setLinkedId] = useState(() => linkedQueryOf(new URL(location.href)));
  const linked = useLinkedQuery(id, linkedId);
  // 세트의 문서가 있을 때만 읽는다. "문서가 든 지식베이스" 표의 "최근 평가"가 쓴다.
  const pairs = useEvaluationPairs((set.data?.document_count ?? 0) > 0, {
    followActive: false,
  });
  const close = (): void => {
    setOverlay(null);
  };
  const forgetLinked = (): void => {
    const url = new URL(location.href);
    url.searchParams.delete("query");
    history.replaceState(history.state, "", url);
    setLinkedId(null);
  };
  // 다른 창을 열면 주소의 질의는 잊는다. 아직 읽는 중이던 값이 나중에 와서, 방금 저장한 것보다 옛 값으로 채운 수정 창이 열리지
  // 않게 한다.
  const openOverlay = (next: Overlay): void => {
    if (linkedId !== null) {
      forgetLinked();
    }
    setOverlay(next);
  };
  // 질의를 추가하거나 고치거나 지우면 세트의 수와 확인 필요도 달라진다.
  const closeAndRefresh = (): void => {
    set.refresh();
    queries.refresh();
    close();
  };
  const changeFilter = (next: QueryFilter): void => {
    writeFilterToAddress(next);
    setFilter(next);
  };

  const error = set.failure?.error;
  // 처음 읽을 때 없던 세트도, 화면을 연 사이 삭제된 세트도 같은 안내 화면이다(낡은 값을 남기지 않는다).
  if (error instanceof RequestFailure && error.problem?.code === "evaluation_set_not_found") {
    return <EvaluationSetNotFound />;
  }
  const detail = set.data;
  if (detail === undefined) {
    if (set.failure !== null) {
      const { message, requestId } = describeFailure(set.failure.error);
      return (
        <FailureAlert title="평가 세트를 읽지 못했습니다" message={message} requestId={requestId} />
      );
    }
    return <p className="text-body text-text-muted">평가 세트를 읽는 중입니다.</p>;
  }
  const failure = set.failure ?? queries.failure;

  return (
    <>
      {linkedId === null || linked.failure === null ? null : (
        <LinkedQueryFailure error={linked.failure.error} onRetry={linked.refresh} />
      )}
      {linkedId === null || linked.data === undefined || overlay !== null ? null : (
        <EvaluationQueryEditor
          setId={id}
          query={linked.data}
          onSaved={() => {
            forgetLinked();
            closeAndRefresh();
          }}
          onClose={forgetLinked}
        />
      )}
      {failure === null ? null : (
        <ReadFailureAlert
          since={failure.since}
          readAt={set.failure === null ? queries.readAt : set.readAt}
          error={failure.error}
        />
      )}
      {pairs.failure === null ? null : (
        <ReadFailureAlert
          since={pairs.failure.since}
          readAt={pairs.readAt}
          error={pairs.failure.error}
        />
      )}
      <EvaluationSetOverview
        set={detail}
        pairs={pairs.data ?? null}
        onStart={() => {
          openOverlay({ kind: "start" });
        }}
        onUploadAgain={() => {
          openOverlay({ kind: "upload" });
        }}
        onRename={() => {
          openOverlay({ kind: "rename" });
        }}
        onDelete={() => {
          openOverlay({ kind: "delete-set" });
        }}
        onShowNeedsCheck={() => {
          // 알림의 수는 세트 전체의 수라, 다른 거르기를 풀어야 그 수만큼 보인다.
          changeFilter({ ...NO_FILTER, needsCheck: true });
        }}
      />
      <EvaluationQueries
        total={detail.query_count}
        tags={detail.tags}
        needsCheckCount={detail.needs_check.query_count}
        knowledgeBase={detail.needs_check.knowledge_base?.name ?? null}
        filter={filter}
        queries={queries.data?.rows ?? null}
        reading={queries.failure === null}
        hasMore={queries.data?.hasMore ?? false}
        loadingMore={queries.loadingMore}
        moreFailure={queries.moreFailure}
        onFilter={changeFilter}
        onMore={queries.loadMore}
        onAdd={() => {
          openOverlay({ kind: "add-query" });
        }}
        onEdit={(query) => {
          openOverlay({ kind: "edit-query", query });
        }}
        onDelete={(query) => {
          openOverlay({ kind: "delete-query", query });
        }}
      />
      {overlay?.kind === "upload" ? (
        <EvaluationCsvUpload
          destination={{
            kind: "again",
            id: detail.id,
            name: detail.name,
            queryCount: detail.query_count,
          }}
          onClose={close}
          onDone={closeAndRefresh}
          onShowNeedsCheck={() => {
            changeFilter({ ...NO_FILTER, needsCheck: true });
            closeAndRefresh();
          }}
          onUncertain={() => {
            set.refresh();
            queries.refresh();
          }}
        />
      ) : null}
      {overlay?.kind === "start" ? (
        <EvaluationStart preset={{ setId: detail.id }} onClose={close} />
      ) : null}
      {overlay?.kind === "rename" ? (
        <EvaluationSetRename set={detail} onSaved={closeAndRefresh} onClose={close} />
      ) : null}
      {overlay?.kind === "delete-set" ? (
        <EvaluationSetRemove
          id={detail.id}
          name={detail.name}
          queryCount={detail.query_count}
          onGone={set.refresh}
          onDeleted={() => {
            goTo("/evaluations?tab=sets");
          }}
          onClose={close}
        />
      ) : null}
      {overlay?.kind === "add-query" || overlay?.kind === "edit-query" ? (
        <EvaluationQueryEditor
          setId={detail.id}
          query={overlay.kind === "edit-query" ? overlay.query : null}
          onSaved={closeAndRefresh}
          onClose={close}
        />
      ) : null}
      {overlay?.kind === "delete-query" ? (
        <EvaluationQueryRemove
          setId={detail.id}
          query={overlay.query}
          onDeleted={closeAndRefresh}
          onClose={close}
        />
      ) : null}
    </>
  );
}

export function EvaluationSetPage({ id }: { readonly id: string }) {
  return (
    <AdminScreen current="evaluations">
      {isUuidShape(id) ? <Content key={id} id={id} /> : <EvaluationSetNotFound />}
    </AdminScreen>
  );
}
