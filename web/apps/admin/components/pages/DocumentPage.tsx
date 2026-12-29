"use client";

// 문서 하나의 화면(`/documents/<식별자>`, admin 명세 "화면", 그려 둔 보드 doc-view). 문서를 읽어 머리(제목, 상태, 사실 칸)를 그리고,
// 왼쪽에 파서가 낸 파싱 결과, 오른쪽에 조각 목록을 나란히 둔다. 조각을 고르면 그 조각이 덮는 블록(`block_range`)을 파싱 결과에서
// 칠하고 그 자리로 옮긴다. 파싱 결과는 100개씩 나눠 읽으므로, 고른 조각의 첫 블록이 지금 토막 밖이면 그 블록 앞 열 개부터의 토막을
// 새로 읽는다. 문서가 아직 끝나지 않았으면(대기, 수집 중) 5초마다 다시 읽어 수집이 끝나는 대로 조각과 파싱 결과가 나타나게 한다
// (`hooks/usePolledRead`).
//
// 서버는 쪽 번호가 아니라 "마지막으로 본 조각의 차례"(`after`)로 조각 목록을 넘기므로, 이 화면이 지나온 쪽의 `after` 를 쌓아 두고
// 이전으로 돌아올 때 하나씩 꺼낸다(문서 목록과 같은 방식이다). 문서를 읽지 못하면 조각과 파싱 결과는 요청하지 않는다.

import { type ReactNode, useEffect, useRef, useState } from "react";
import type { DocumentRow } from "../../api/documents";
import {
  fileNameOf,
  isPdf,
  originalPath,
  viewerAddress,
  type ViewerTarget,
} from "../../api/documents/original";
import { CONTENT_WINDOW, type ChunkRow } from "../../api/documents/view";
import { describeFailure } from "../../api/failure";
import { folderOf } from "../../format/sources";
import {
  chunkNumber,
  emptyChunksMessage,
  emptyContentMessage,
  indexedKnowledgeBases,
  type KnowledgeBaseVersions,
} from "../../format/documents";
import { useSources } from "../../hooks/queries/documents";
import { useKnowledgeBaseList } from "../../hooks/queries/knowledgeBases";
import { useOriginalProbe } from "../../hooks/queries/documents/original";
import {
  isUnfinished,
  type ReingestAction,
  useChunks,
  useContent,
  useDocument,
  useReingestDocument,
} from "../../hooks/queries/documents/view";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ChunkPanel } from "../organisms/ChunkPanel";
import { BackToDocuments, DocumentHeader, type Searchable } from "../organisms/DocumentHeader";
import { ChunkKnowledgeBasePicker, DocumentIndexLines } from "../organisms/DocumentIndexes";
import { NoKnowledgeBasePanel } from "../organisms/NoKnowledgeBasePanel";
import { OriginalPanel } from "../organisms/OriginalPanel";
import {
  type DocumentTab,
  ParsedContentPanel,
  type Selection,
} from "../organisms/ParsedContentPanel";
import { AdminScreen } from "./AdminScreen";

/** 조각을 골라 다른 토막으로 옮길 때, 그 블록 앞에 남기는 블록 수. 칠한 자리가 토막의 첫머리에 붙지 않게 한다. */
const LEAD = 10;

/** 읽지 못한 값을 알린다. 읽어 둔 값이 있으면 그 값을 두고 경고만, 한 번도 읽지 못했으면 읽지 못했다는 알림을 한다. */
function notice(
  read: {
    readonly data: unknown;
    readonly readAt: Date | null;
    readonly failure: { readonly since: Date; readonly error: unknown } | null;
  },
  title: string,
) {
  if (read.failure === null) {
    return null;
  }
  if (read.data !== undefined) {
    return (
      <ReadFailureAlert
        since={read.failure.since}
        readAt={read.readAt}
        error={read.failure.error}
      />
    );
  }
  const { message, requestId } = describeFailure(read.failure.error);
  return <FailureAlert title={title} message={message} requestId={requestId} />;
}

interface Picked {
  readonly chunk: ChunkRow;
  /** 누를 때마다 커진다. 같은 조각을 다시 눌러도 파싱 결과가 그 자리로 다시 옮겨 간다. */
  readonly serial: number;
}

/**
 * 원본 탭의 안. 탭을 열 때 서 원본을 한 번 불러 본다(`useOriginalProbe`). 탭을 닫으면 사라지므로 다시 열면 다시 불러 본다.
 * 고른 조각이 있으면 그 조각이 나온 쪽으로 뷰어를 연다. 같은 `<iframe>` 에서 주소의 해시만 바뀌면 뷰어가 따라 넘어간다.
 */
function OriginalTab({
  row,
  target,
  folder,
}: {
  readonly row: DocumentRow;
  readonly target: ViewerTarget | null;
  readonly folder: string | null;
}) {
  const probe = useOriginalProbe(row.id);
  return (
    <OriginalPanel
      probe={probe}
      pdf={isPdf(row)}
      viewerSrc={viewerAddress(row.id, target)}
      downloadHref={originalPath(row.id)}
      fileName={fileNameOf(row.key)}
      folder={folder}
    />
  );
}

/**
 * 문서가 지식베이스 둘 이상에 든 때 머리의 지식베이스 칸에 서는 줄들. 버전 번호는 문서에 없어 지식베이스 목록에서 읽는다. 이
 * 부품은 그때만 서므로 한 지식베이스에만 든 문서의 화면은 지식베이스 목록을 읽지 않는다. 목록을 읽는 동안이나 읽지 못했을 때는 번호
 * 없이 "현재 색인 버전"이라 쓴다.
 */
function IndexNote({
  indexes,
  documentStatus,
}: {
  readonly indexes: DocumentRow["indexes"];
  readonly documentStatus: DocumentRow["status"];
}) {
  const read = useKnowledgeBaseList();
  const versions = new Map<string, KnowledgeBaseVersions>(
    (read.data?.knowledgeBases ?? []).map((knowledgeBase) => [
      knowledgeBase.id,
      {
        current: knowledgeBase.current_index_version?.number ?? null,
        building: knowledgeBase.building?.number ?? null,
      },
    ]),
  );
  return (
    <DocumentIndexLines
      indexes={indexes}
      versions={read.data === undefined ? null : versions}
      documentStatus={documentStatus}
    />
  );
}

function Loaded({
  row,
  readFailure,
  reingest,
}: {
  readonly row: DocumentRow;
  /** 문서를 다시 읽다 실패했다는 경고. 없으면 null 이다. */
  readonly readFailure: ReactNode;
  /** 다시 수집 단추가 쓰는 동작. */
  readonly reingest: ReingestAction;
}) {
  const unfinished = isUnfinished(row);
  // 다시 수집이 거절된 뒤 문서를 다시 읽었더니 상태가 달라졌으면(다른 운영자가 먼저 눌렀다) 훅이 그 실패를 걷는다.
  const reingestFailure = reingest.failure === null ? null : describeFailure(reingest.failure);
  // 지나온 쪽의 `after`(그 쪽 마지막 조각의 차례)를 쌓는다. 첫 쪽은 비어 있다.
  const [trail, setTrail] = useState<readonly number[]>([]);
  const [start, setStart] = useState(0);
  const [picked, setPicked] = useState<Picked | null>(null);
  const [tab, setTab] = useState<DocumentTab>("parsed");
  // 조각을 읽을 지식베이스. 운영자가 고르기 전에는 null 이고, 서버가 이름순 첫째를 고른다. 문서가 한 지식베이스에만 들면 고를 칸이
  // 없다. 고른 지식베이스가 문서의 목록에서 사라지면(그룹을 옮겼다) 다시 서버가 고르게 한다.
  const knowledgeBases = indexedKnowledgeBases(row.indexes);
  const [chosen, setChosen] = useState<string | null>(null);
  const chosenNow = knowledgeBases.some((candidate) => candidate.id === chosen) ? chosen : null;
  if (chosen !== null && chosenNow === null) {
    // 같은 문서를 다른 그룹으로 다시 수집해 고른 지식베이스에서 빠졌다. 지나온 쪽과 고른 조각은 그 지식베이스의 것이라, 서버가
    // 고른 다른 지식베이스의 조각에 이어 쓰지 않도록 렌더 중에 비운다(그 지식베이스의 쪽 커서로 다른 지식베이스를 읽지 않는다).
    setChosen(null);
    setTrail([]);
    setPicked(null);
  }
  const sources = useSources();
  const chunks = useChunks(
    { documentId: row.id, after: trail.at(-1) ?? null, knowledgeBase: chosenNow },
    unfinished,
  );
  const content = useContent(row.id, start, unfinished);

  // 수집이 끝난 순간 조각과 파싱 결과를 바로 다시 읽는다. 이 효과가 없을 때 "수집 중이던 문서가 끝나면 5초 안에" 시험이 읽기 0회로
  // 빨개졌다(관찰). 원인은 문서를 다시 읽어 화면이 다시 그려질 때마다 조각과 파싱 결과의 읽기 주기가 처음부터 다시 세어져서
  // 주기가 오지 않는 것으로 본다(어림이다. SWR 안에서 재지는 않았다).
  const wasUnfinished = useRef(unfinished);
  useEffect(() => {
    if (wasUnfinished.current && !unfinished) {
      chunks.refresh();
      content.refresh();
    }
    wasUnfinished.current = unfinished;
  }, [unfinished, chunks, content]);

  // 파싱 결과의 블록 전체 수. 토막을 옮겨 새 토막을 읽는 동안(또는 읽지 못했을 때)에도 마지막으로 읽은 수를 두어, 범위 넘기기가
  // 사라지지 않고 이전으로 돌아갈 길이 남게 한다. 문서 하나의 화면 안에서만 산다(`Content` 가 문서마다 키를 준다).
  const [blockTotal, setBlockTotal] = useState(0);
  const readTotal = content.data?.total;
  if (readTotal !== undefined && readTotal !== blockTotal) {
    setBlockTotal(readTotal);
  }

  const list = chunks.data;
  // 머리의 검색 칸은 쪽을 넘겨 새 쪽을 처음 읽는 동안에도 마지막으로 읽은 값을 둔다. 읽기 값은 쪽(키)마다 따로라 그동안 `list` 가
  // 비는데, 지식베이스와 버전과 조각 수는 쪽을 넘겨도 바뀌지 않아 "읽는 중입니다"로 되돌릴 까닭이 없다.
  const [facts, setFacts] = useState<Searchable | null>(null);
  if (
    list !== undefined &&
    (facts === null ||
      facts.knowledgeBase !== list.knowledge_base ||
      facts.indexVersion !== list.index_version ||
      facts.chunkTotal !== list.total)
  ) {
    setFacts({
      knowledgeBase: list.knowledge_base,
      indexVersion: list.index_version,
      chunkTotal: list.total,
    });
  }
  // 조각을 지워 뒤쪽이 비면 앞 쪽으로 돌아간다. 빈 쪽을 남기지 않는다.
  const emptyBehind = list !== undefined && list.chunks.length === 0 && trail.length > 0;
  useEffect(() => {
    if (emptyBehind) {
      setTrail((current) => current.slice(0, -1));
    }
  }, [emptyBehind]);

  const last = list?.chunks.at(-1);
  const selection: Selection | null =
    picked === null
      ? null
      : {
          serial: picked.serial,
          number: chunkNumber(picked.chunk),
          range: picked.chunk.location.block_range,
        };

  // 원본 탭은 임시 삭제한 가져온 문서에는 두지 않는다(원천의 파일을 다시 읽을 수 없다). 임시 삭제한 밀어 넣은 문서는 보관한 원본이
  // 있어 둔다. 원천을 아직 읽지 못했거나 지운 원천이면 어느 쪽인지 모르므로 두지 않는다.
  const source = sources.data?.find((candidate) => candidate.name === row.source) ?? null;
  const hasOriginal = row.deleted_at === null || source?.kind === "push";
  const page = picked?.chunk.location.page ?? null;
  const target: ViewerTarget | null =
    picked === null || page === null ? null : { page, serial: picked.serial };

  function pick(chunk: ChunkRow): void {
    setPicked((current) => ({ chunk, serial: (current?.serial ?? 0) + 1 }));
    const first = chunk.location.block_range[0];
    if (first < start || first >= start + CONTENT_WINDOW) {
      setStart(Math.max(0, first - LEAD));
    }
  }

  return (
    <>
      {readFailure}
      {reingestFailure === null ? null : (
        <FailureAlert
          title="다시 수집하지 못했습니다"
          message={reingestFailure.message}
          requestId={reingestFailure.requestId}
        />
      )}
      <DocumentHeader
        document={row}
        searchable={facts}
        indexNote={
          knowledgeBases.length >= 2 ? (
            <IndexNote indexes={row.indexes} documentStatus={row.status} />
          ) : undefined
        }
        reingesting={reingest.pending}
        onReingest={() => {
          void reingest.run();
        }}
      />
      <div className="flex flex-col gap-8 wide:flex-row wide:items-start">
        <ParsedContentPanel
          blocks={content.data?.blocks ?? null}
          total={blockTotal}
          start={start}
          size={CONTENT_WINDOW}
          selection={selection}
          reading={content.failure === null}
          emptyMessage={emptyContentMessage(row.overall_status)}
          notice={notice(content, "파싱 결과를 읽지 못했습니다")}
          busy={content.isValidating}
          onWindowChange={setStart}
          tab={tab}
          onTabChange={setTab}
          original={
            hasOriginal ? (
              <OriginalTab
                row={row}
                target={target}
                folder={source === null ? null : folderOf(source)}
              />
            ) : null
          }
        />
        {row.overall_status === "no_knowledge_base" ? (
          <NoKnowledgeBasePanel
            group={row.group}
            notice={notice(chunks, "조각을 읽지 못했습니다")}
          />
        ) : (
          <ChunkPanel
            chunks={list?.chunks ?? null}
            total={list?.total ?? 0}
            selectedId={picked?.chunk.id ?? null}
            reading={chunks.failure === null}
            emptyMessage={emptyChunksMessage(row.overall_status, list?.knowledge_base ?? null)}
            notice={notice(chunks, "조각을 읽지 못했습니다")}
            canPrevious={trail.length > 0}
            canNext={last !== undefined && list !== undefined && chunkNumber(last) < list.total}
            busy={chunks.isValidating}
            picker={
              knowledgeBases.length >= 2 ? (
                <ChunkKnowledgeBasePicker
                  knowledgeBases={knowledgeBases}
                  value={chosenNow ?? knowledgeBases[0]?.id ?? ""}
                  onChange={(id) => {
                    // 지식베이스마다 조각이 다르다. 지나온 쪽과 고른 조각은 다른 지식베이스의 것이라 비운다.
                    setChosen(id);
                    setTrail([]);
                    setPicked(null);
                  }}
                />
              ) : undefined
            }
            onSelect={pick}
            onPrevious={() => {
              setTrail((current) => current.slice(0, -1));
            }}
            onNext={() => {
              if (last !== undefined) {
                setTrail((current) => [...current, last.ordinal]);
              }
            }}
          />
        )}
      </div>
    </>
  );
}

function Content({ id }: { readonly id: string }) {
  const read = useDocument(id);
  const reingest = useReingestDocument(id, read);
  const failure = read.failure === null ? null : describeFailure(read.failure.error);

  if (read.data === undefined) {
    return (
      <>
        <BackToDocuments />
        {failure === null ? (
          <p className="text-body text-text-muted">문서를 읽는 중입니다.</p>
        ) : (
          <FailureAlert
            title="문서를 읽지 못했습니다"
            message={failure.message}
            requestId={failure.requestId}
          />
        )}
      </>
    );
  }
  return (
    <Loaded
      row={read.data}
      reingest={reingest}
      readFailure={
        read.failure === null ? null : (
          <ReadFailureAlert
            since={read.failure.since}
            readAt={read.readAt}
            error={read.failure.error}
          />
        )
      }
    />
  );
}

export function DocumentPage({ id }: { readonly id: string }) {
  return (
    <AdminScreen current="documents">
      <Content key={id} id={id} />
    </AdminScreen>
  );
}
