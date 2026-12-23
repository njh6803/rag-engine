"use client";

// 문서 화면(`/documents`, admin 명세 "화면", 보드 doc-list, doc-upload, doc-delete). 문서를 원천, 그룹, 상태로 거르고 제목이나 키로 찾고,
// 실패한 문서의 사유를 보고, 파일을 올리고, 올린 문서를 지우고 복구한다. 대기나 수집 중인 문서가 보이면 5초마다 다시 읽는다
// (`hooks/usePolledRead`).
//
// 서버는 쪽 번호가 아니라 "마지막으로 본 항목"(`after`)으로 넘기므로, 이 화면이 지나온 쪽의 `after` 를 쌓아 두고 이전으로 돌아올 때
// 하나씩 꺼낸다. 거르기를 바꾸면 쌓아 둔 것을 비우고 첫 쪽으로 간다. 찾는 글은 입력이 멈춘 뒤에 보낸다.

import { Button } from "@rag-engine/ui";
import { useEffect, useMemo, useState } from "react";
import {
  type DocumentQuery,
  type DocumentRow,
  type OverallStatus,
  PAGE_SIZE,
} from "../../api/documents";
import { describeFailure } from "../../api/failure";
import { defaultGroupOf, groupParamOf, isUnused } from "../../format/groups";
import { useGroups } from "../../hooks/queries/groups";
import {
  useDeleteDocument,
  useDocuments,
  useRefreshDocuments,
  useRestoreDocument,
  useSources,
  useUploadQueue,
} from "../../hooks/queries/documents";
import { useDebouncedValue } from "../../hooks/useDebouncedValue";
import { FailureAlert } from "../molecules/FailureAlert";
import { Pager } from "../molecules/Pager";
import { NoKnowledgeBaseNote } from "../molecules/NoKnowledgeBaseNote";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { DeleteDocumentDialog } from "../organisms/DeleteDocumentDialog";
import { DocumentFilters } from "../organisms/DocumentFilters";
import { DocumentTable, type SourceKinds } from "../organisms/DocumentTable";
import { UploadDialog } from "../organisms/UploadDialog";
import { AdminScreen } from "./AdminScreen";

/** 찾는 글을 서버로 보내기 전에 입력이 멈추기를 기다리는 시간. */
const SEARCH_DELAY_MS = 300;

const COUNT = new Intl.NumberFormat("ko-KR");

interface Filters {
  readonly source: string | null;
  /** 고른 그룹의 UUID. 주소의 `group` 질의와 같이 움직인다(그룹 화면의 "문서 목록에서 보기"가 이 주소로 온다). */
  readonly group: string | null;
  readonly status: OverallStatus | null;
  readonly includeDeleted: boolean;
}

/** 이 화면은 로그인 뒤 브라우저에서만 그려지므로 주소를 바로 읽는다(`AdminScreen`). */
function groupFromAddress(): string | null {
  return typeof location === "undefined" ? null : groupParamOf(location.search);
}

/** 고른 그룹을 주소에 싣는다. 새로 고치거나 주소를 건네도 같은 거르기가 남는다. 기록은 쌓지 않는다. */
function writeGroupToAddress(group: string | null): void {
  const url = new URL(location.href);
  if (group === null) {
    url.searchParams.delete("group");
  } else {
    url.searchParams.set("group", group);
  }
  history.replaceState(history.state, "", url);
}

function DocumentsScreen({ maxUploadMb }: { readonly maxUploadMb: number }) {
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState<Filters>(() => ({
    source: null,
    group: groupFromAddress(),
    status: null,
    includeDeleted: false,
  }));
  // 파일 올리기 창에서 사람이 고른 그룹. 고르지 않았으면 기본 그룹이다.
  const [uploadChoice, setUploadChoice] = useState<string | null>(null);
  // 지나온 쪽의 `after` 를 쌓는다. 첫 쪽은 비어 있고, 둘째 쪽은 첫 쪽의 마지막 문서의 식별자 하나다.
  const [trail, setTrail] = useState<readonly string[]>([]);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [deleting, setDeleting] = useState<DocumentRow | null>(null);

  const settledSearch = useDebouncedValue(search.trim(), SEARCH_DELAY_MS);
  const query: DocumentQuery = useMemo(
    () => ({ search: settledSearch, ...filters, after: trail.at(-1) ?? null }),
    [settledSearch, filters, trail],
  );

  const documents = useDocuments(query);
  const sources = useSources();
  const groups = useGroups();
  const groupList = groups.data;
  // 올릴 그룹. 고른 그룹이 목록에 없으면(그사이 삭제됐다) 고르지 않은 것으로 보아 기본 그룹을 쓴다. 목록을 아직 읽지
  // 못했으면 그룹을 싣지 않고 서버가 기본 그룹에 넣게 한다.
  const chosenGroup =
    uploadChoice !== null && groupList?.some((entry) => entry.id === uploadChoice) === true
      ? uploadChoice
      : null;
  const uploadGroup =
    chosenGroup ?? (groupList === undefined ? null : (defaultGroupOf(groupList)?.id ?? null));
  const refresh = useRefreshDocuments();
  const upload = useUploadQueue({
    maxUploadMb,
    group: uploadGroup,
    onReceived: () => {
      void refresh();
    },
  });
  const remove = useDeleteDocument();
  const restore = useRestoreDocument();
  const [restoring, setRestoring] = useState<string | null>(null);

  const kinds: SourceKinds = useMemo(
    () => new Map((sources.data ?? []).map((source) => [source.name, source.kind])),
    [sources.data],
  );
  const sourceNames = (sources.data ?? []).map((source) => source.name);

  function change(next: Partial<Filters>): void {
    setFilters((current) => ({ ...current, ...next }));
    setTrail([]);
  }

  function closeUpload(): void {
    upload.abort();
    setUploadOpen(false);
  }

  const list = documents.data;
  // 뒤쪽의 문서를 지워 그 쪽이 비면(앞 쪽에 문서가 남아 있다) 앞 쪽으로 돌아간다. 빈 쪽을 남기지 않는다.
  const emptyBehind = list !== undefined && list.documents.length === 0 && trail.length > 0;
  useEffect(() => {
    if (emptyBehind) {
      setTrail((current) => current.slice(0, -1));
    }
  }, [emptyBehind]);
  const page = trail.length + 1;
  const pages = list === undefined ? 1 : Math.max(1, Math.ceil(list.total / PAGE_SIZE));
  const from = list === undefined || list.documents.length === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const to = list === undefined || from === 0 ? 0 : from + list.documents.length - 1;
  const lastId = list?.documents.at(-1)?.id;
  const failed = documents.failure === null ? null : describeFailure(documents.failure.error);
  // 그룹으로 거르고 그 그룹이 어느 지식베이스에도 들지 않았으면 문서들이 검색되지 않는다는 안내를 보인다. 상태 거르기나 쪽
  // 넘김과 상관없이 고른 그룹으로 판정한다. 그룹 목록을 아직 읽지 못했으면 보이지 않는다.
  const filteredGroup =
    filters.group === null ? undefined : groupList?.find((entry) => entry.id === filters.group);
  const noKnowledgeBaseGroup =
    filteredGroup !== undefined && isUnused(filteredGroup) ? filteredGroup.name : null;
  const narrowed =
    settledSearch !== "" ||
    filters.source !== null ||
    filters.group !== null ||
    filters.status !== null;

  return (
    <>
      <ScreenHeader
        title="문서"
        count={list === undefined ? undefined : COUNT.format(list.total)}
        description="원천에서 들어온 문서와 그 상태입니다. 문서를 열면 어떻게 잘렸는지 봅니다."
        action={
          <Button
            variant="primary"
            onClick={() => {
              setUploadOpen(true);
            }}
          >
            파일 올리기
          </Button>
        }
      />
      <DocumentFilters
        search={search}
        onSearch={(value) => {
          setSearch(value);
          setTrail([]);
        }}
        sources={sourceNames}
        source={filters.source}
        onSource={(source) => {
          change({ source });
        }}
        groups={groupList ?? null}
        group={filters.group}
        onGroup={(group) => {
          writeGroupToAddress(group);
          change({ group });
        }}
        status={filters.status}
        onStatus={(status) => {
          change({ status });
        }}
        includeDeleted={filters.includeDeleted}
        onIncludeDeleted={(includeDeleted) => {
          change({ includeDeleted });
        }}
      />
      {documents.failure !== null && list !== undefined ? (
        <ReadFailureAlert
          since={documents.failure.since}
          readAt={documents.readAt}
          error={documents.failure.error}
        />
      ) : null}
      {sources.failure === null ? null : (
        <FailureAlert
          title="원천 목록을 읽지 못했습니다"
          message={`${describeFailure(sources.failure.error).message} ${
            sources.data === undefined
              ? "읽을 때까지 지우기와 복구 단추가 보이지 않습니다."
              : "마지막으로 읽은 원천 목록으로 지우기와 복구 단추를 보입니다."
          }`}
          requestId={describeFailure(sources.failure.error).requestId}
        />
      )}
      {restore.failure === null ? null : (
        <FailureAlert
          title="문서를 복구하지 못했습니다"
          message={describeFailure(restore.failure).message}
          requestId={describeFailure(restore.failure).requestId}
        />
      )}
      {list === undefined || noKnowledgeBaseGroup === null ? null : (
        <NoKnowledgeBaseNote group={noKnowledgeBaseGroup} />
      )}
      {list === undefined ? (
        failed === null ? (
          <p className="text-body text-text-muted">문서를 읽는 중입니다.</p>
        ) : (
          <FailureAlert
            title="문서를 읽지 못했습니다"
            message={failed.message}
            requestId={failed.requestId}
          />
        )
      ) : list.documents.length === 0 ? (
        <p className="text-body text-text-muted">
          {narrowed || filters.includeDeleted
            ? "조건에 맞는 문서가 없습니다."
            : "아직 문서가 없습니다. 파일을 올리거나 원천을 연결하세요."}
        </p>
      ) : (
        <DocumentTable
          documents={list.documents}
          kinds={kinds}
          restoring={restoring}
          onDelete={(document) => {
            remove.clear();
            setDeleting(document);
          }}
          onRestore={(document) => {
            setRestoring(document.id);
            void restore.run(document).finally(() => {
              setRestoring(null);
            });
          }}
        />
      )}
      {list === undefined ? null : (
        <Pager
          total={list.total}
          from={from}
          to={to}
          page={page}
          pages={pages}
          busy={documents.isValidating}
          onPrevious={() => {
            setTrail((current) => current.slice(0, -1));
          }}
          onNext={() => {
            // 찾는 글을 바꾼 뒤 확정되기 전(300ms)에는 화면이 앞 검색의 결과라서, 그 마지막 문서를 `after` 로 쌓지 않는다.
            if (lastId !== undefined && search.trim() === settledSearch) {
              setTrail((current) => [...current, lastId]);
            }
          }}
        />
      )}
      {uploadOpen ? (
        <UploadDialog
          items={upload.items}
          active={upload.active}
          maxUploadMb={maxUploadMb}
          groups={groupList ?? null}
          group={uploadGroup}
          onGroup={setUploadChoice}
          onPick={upload.add}
          onClose={closeUpload}
        />
      ) : null}
      {deleting === null ? null : (
        <DeleteDocumentDialog
          title={deleting.title}
          pending={remove.pending}
          failure={remove.failure}
          onConfirm={() => {
            void remove.run(deleting).then((done) => {
              if (done) {
                setDeleting(null);
              }
            });
          }}
          onCancel={() => {
            setDeleting(null);
          }}
        />
      )}
    </>
  );
}

export function DocumentsPage() {
  return (
    <AdminScreen current="documents">
      {(me) => <DocumentsScreen maxUploadMb={me.max_upload_mb} />}
    </AdminScreen>
  );
}
