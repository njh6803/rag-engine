// 문서 하나의 화면 머리(admin 명세 "화면", 그려 둔 보드 doc-view). 위에 문서 목록으로 돌아가는 링크, 제목과 상태 배지, "원천 x, 키 y"
// 줄, 사실 칸(그룹, 형식, 크기, 갱신, 지식베이스)이다. 그룹 이름은 그 그룹의 화면(`/groups/<UUID>`)으로 가는 링크다. 실패하거나 건너뛴 문서는 그 사유를 알림으로 붙인다. 실패 알림에는 검색되는지를 사유 아래에 더
// 적고(어느 지식베이스에도 들지 않은 문서에는 적을 것이 없다), 실패하지 않았는데 옛 설정의 조각으로 검색되는 문서는 알림으로 알린다(qdrant-search 티켓 05). 검색 사본에 반영되기를 기다리는 문서는 까닭을 알림으로 알린다(티켓 17). 임베딩 모델이 바뀐 지식베이스에 든 문서는 검색이 오류로 답할 수 있다고 알리고, 그 지식베이스는 검색된다고 적지 않는다(티켓 25). 서버가 준 글(제목, 원천, 키)은
// 글자로만 그린다. 실패하거나 건너뛴 문서에만 "다시 수집" 단추를 오른쪽에 둔다(admin 17). 원본 내려받기는 원본 탭(admin 18)이 낸다.
import { Alert, Button } from "@rag-engine/ui";
import Link from "next/link";
import type { ReactNode } from "react";
import type { DocumentRow } from "../../api/documents";
import {
  fileTypeOf,
  modelChangedWarning,
  isReflecting,
  searchSentences,
  sizeOf,
  visibleIndexes,
  waitingAlert,
} from "../../format/documents";
import { badgeOf, reasonOf, shortTime } from "./DocumentTable";
import { StateBadge } from "../atoms/StateBadge";

/**
 * 그 문서의 조각을 읽은 지식베이스와 버전. 아직 읽지 못했으면 null 이다. 서버는 임시 삭제한 문서에도 볼 버전의 번호를 채우고 조각만
 * 비워 답하고, 실패한 문서도 앞서 만든 조각이 남을 수 있으므로, 검색되는지는 그 버전에 든 조각 수(`chunkTotal`)로 가른다.
 */
export interface Searchable {
  readonly knowledgeBase: string | null;
  readonly indexVersion: number | null;
  /** 그 버전에 든 그 문서의 조각 수. */
  readonly chunkTotal: number;
}

interface DocumentHeaderProps {
  readonly document: DocumentRow;
  readonly searchable: Searchable | null;
  /** "다시 수집" 단추를 눌렀을 때. 단추는 실패하거나 건너뛴 문서에만 보인다. */
  readonly onReingest: () => void;
  /** 다시 수집 요청이 가는 중이다. 단추가 눌림을 막고 진행을 보인다. */
  readonly reingesting: boolean;
  /**
   * 문서가 지식베이스 둘 이상에 든 때 지식베이스 칸에 쓸 지식베이스마다의 색인 상태. 없으면 칸은 한 지식베이스의 검색 모양
   * (`searchable`)을 쓴다.
   */
  readonly indexNote?: ReactNode;
}

/** 다시 수집할 수 있는 문서인가. 서버도 실패하거나 건너뛴 문서만 받는다(`document_not_retryable`). */
function isReingestable(document: DocumentRow): boolean {
  return document.overall_status === "failed" || document.overall_status === "skipped";
}

function SearchableText({
  searchable,
  index,
}: {
  readonly searchable: Searchable | null;
  readonly index: DocumentRow["indexes"][number] | undefined;
}) {
  if (searchable === null) {
    return <span className="text-text-muted">읽는 중입니다</span>;
  }
  if (searchable.knowledgeBase === null) {
    return <>어느 지식베이스에도 들지 않아 검색되지 않습니다</>;
  }
  const name = (
    <span className="font-mono text-mono wrap-anywhere">{searchable.knowledgeBase}</span>
  );
  if (searchable.indexVersion === null) {
    return <>{name} 아직 검색되는 색인 버전이 없습니다</>;
  }
  if (searchable.chunkTotal === 0) {
    return (
      <>
        {name} 색인 버전 {searchable.indexVersion}에 없어 검색되지 않습니다
      </>
    );
  }
  if (index?.model_changed === true) {
    return (
      <>
        {name} 색인 버전 {searchable.indexVersion}에서 검색이 안 될 수 있습니다
      </>
    );
  }
  if (index !== undefined && isReflecting(index)) {
    return (
      <>
        {name} 색인 버전 {searchable.indexVersion}에 반영하는 중입니다
      </>
    );
  }
  return (
    <>
      {name} 색인 버전 {searchable.indexVersion}에서{" "}
      {index?.old_settings === true ? "옛 설정으로 " : ""}검색됩니다
    </>
  );
}

// 칸 사이의 세로 줄은 한 줄로 늘어설 때(`wide`)만 긋는다. 좁은 화면에서 칸이 줄을 바꾸면 줄 끝의 세로 줄이 혼자 남는다.
const FACT =
  "flex min-w-0 flex-col gap-1 px-4 py-3 wide:border-r wide:border-border wide:last:border-r-0";

/** 문서 목록으로 돌아가는 링크. 문서를 읽지 못했을 때도 이 링크는 남는다. */
export function BackToDocuments() {
  return (
    <Link
      href="/documents"
      className="flex w-fit items-center gap-1 text-body text-accent hover:text-text"
    >
      <svg
        width="16"
        height="16"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path vectorEffect="non-scaling-stroke" d="m15 18-6-6 6-6" />
      </svg>
      문서 목록
    </Link>
  );
}

export function DocumentHeader({
  document,
  searchable,
  onReingest,
  reingesting,
  indexNote,
}: DocumentHeaderProps) {
  const reason = reasonOf(document);
  const sentences = searchSentences(document);
  // 지식베이스가 하나인 문서의 칸이다. 둘 이상이면 `indexNote` 가 지식베이스마다 쓴다.
  const firstIndex = visibleIndexes(document.indexes)[0];
  const warning = modelChangedWarning(document);
  const waiting = waitingAlert(document.notice);
  return (
    <div className="flex flex-col gap-3">
      <BackToDocuments />
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="min-w-0 text-title wrap-anywhere">{document.title}</h1>
            <StateBadge state={badgeOf(document)} />
          </div>
          <p className="text-small text-text-muted">
            원천 <span className="font-mono text-mono wrap-anywhere">{document.source}</span>, 키{" "}
            <span className="font-mono text-mono wrap-anywhere">{document.key}</span>
          </p>
        </div>
        {isReingestable(document) ? (
          // 그려 둔 보드는 실패 문서의 단추만 주 단추로 두고(doc-failed), 건너뜀은 보조 단추다(doc-skipped).
          <Button
            variant={document.overall_status === "failed" ? "primary" : "secondary"}
            loading={reingesting}
            onClick={onReingest}
          >
            다시 수집
          </Button>
        ) : null}
      </header>
      {reason === null ? null : document.overall_status === "failed" ? (
        <Alert tone="danger" title="수집하지 못했습니다">
          <div className="flex flex-col gap-1">
            <p>{reason}</p>
            {sentences.map((sentence) => (
              <p key={sentence}>{sentence}</p>
            ))}
            {warning === null ? null : (
              <p>
                {warning.title}. {warning.body}
              </p>
            )}
          </div>
        </Alert>
      ) : (
        <Alert tone="info" title="건너뛴 문서입니다">
          {reason}
        </Alert>
      )}
      {waiting === null ? null : (
        <Alert tone="info" title={waiting.title}>
          {waiting.body}
        </Alert>
      )}
      {document.overall_status !== "failed" && document.notice === "old_settings" ? (
        <Alert tone="info" title="옛 설정으로 검색 중">
          {sentences.join(" ")}
        </Alert>
      ) : null}
      {document.overall_status !== "failed" && warning !== null ? (
        <Alert tone="warning" title={warning.title}>
          {warning.body}
        </Alert>
      ) : null}
      <section aria-label="문서 정보">
        <dl className="flex flex-wrap rounded-l border border-border bg-bg-raised text-body">
          <div className={FACT}>
            <dt className="text-small text-text-muted">그룹</dt>
            <dd>
              <Link
                href={`/groups/${document.group_id}`}
                className="text-accent wrap-anywhere hover:text-text"
              >
                {document.group}
              </Link>
            </dd>
          </div>
          <div className={FACT}>
            <dt className="text-small text-text-muted">형식</dt>
            <dd>{fileTypeOf(document.mime)}</dd>
          </div>
          <div className={FACT}>
            <dt className="text-small text-text-muted">크기</dt>
            <dd className="font-mono text-mono">{sizeOf(document.size_bytes)}</dd>
          </div>
          <div className={FACT}>
            <dt className="text-small text-text-muted">갱신</dt>
            <dd className="font-mono text-mono">{shortTime(document.updated_at)}</dd>
          </div>
          <div className={FACT}>
            <dt className="text-small text-text-muted">지식베이스</dt>
            <dd>
              {indexNote === undefined ? (
                <SearchableText searchable={searchable} index={firstIndex} />
              ) : (
                indexNote
              )}
            </dd>
          </div>
        </dl>
      </section>
    </div>
  );
}
