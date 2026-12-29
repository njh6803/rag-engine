"use client";

// 문서 목록의 표(admin 명세 "화면", 보드 doc-list, doc-list-m). 열은 제목, 원천, 그룹, 상태, 조각, 갱신, 동작이다. 제목은 문서 화면(`/documents/<식별자>`)으로
// 가는 링크이고, 상태 칸에는 상태 배지 아래에 실패와 건너뜀의 사유, 그 아래에 검색 여부의 한 줄(서버의 `notice`, qdrant-search 티켓
// 05)이 선다. 서버가 준 글(제목, 원천, 키)은 글자로만 그린다.
//
// 375 화면은 표가 아니라 한 열의 목록 꼴로 선다(보드 doc-list-m). 줄마다 위에 제목과 배지, 그 아래에 사유와 한 줄, "원천, 그룹,
// 조각 N", "갱신 …", 동작이 선다. 같은 요소를 CSS 로만 다시 늘어놓으므로 DOM 은 하나다(백업 표와 같은 방식). 배지를 제목 옆에
// 올리려고 좁은 폭에서는 상태 칸의 상자를 없애고(`contents`), 표의 뜻이 CSS 에 흔들리지 않게 역할(role)을 적어 둔다.
//
// 동작 열: 밀어 넣는 원천(파일 올리기와 수집 API)의 문서에는 지운 문서면 "복구", 아니면 "지우기"이고, 가져오는 원천(서버 폴더)의
// 문서에는 지우는 법의 안내가 바로 보인다. 가져오는 원천과 지운 원천의 문서는 복구를 서버가 거절하므로(`wrong_source_kind`,
// `source_deleted`) 복구 단추를 두지 않는다. 원천의 갈래를 모르는 문서(지운 원천 등)에는 동작을 두지 않는다.
import { Button } from "@rag-engine/ui";
import Link from "next/link";
import type { ReactNode } from "react";
import type { DocumentRow } from "../../api/documents";
import { messageOfCode } from "../../api/failure/messages";
import { StateBadge, type BadgeState } from "../atoms/StateBadge";
import { DocumentNoticeLine } from "../molecules/DocumentNoticeLine";

export type SourceKinds = ReadonlyMap<string, "push" | "pull">;

interface DocumentTableProps {
  readonly documents: readonly DocumentRow[];
  /** 원천 이름마다의 갈래. 목록에 없는 원천이면 동작을 두지 않는다. */
  readonly kinds: SourceKinds;
  /** 복구하는 중인 문서의 식별자. */
  readonly restoring: string | null;
  readonly onDelete: (document: DocumentRow) => void;
  readonly onRestore: (document: DocumentRow) => void;
}

/** 문서의 전체 상태를 상태 배지의 모양으로 바꾼다. 문서 하나의 화면 머리도 쓴다. */
export function badgeOf(document: DocumentRow): BadgeState {
  switch (document.overall_status) {
    case "waiting":
      return "pending";
    case "ingesting":
      return "running";
    case "indexed":
      return "indexed";
    case "no_knowledge_base":
      return "no_knowledge_base";
    case "skipped":
      return "skipped";
    case "failed":
      return "failed";
    case "deleted":
      return "deleted";
  }
}

const SKIP_REASONS: Readonly<Record<NonNullable<DocumentRow["skip_reason"]>, string>> = {
  encrypted: "암호가 걸려 있습니다",
  no_text: "글자가 없습니다",
};

/** 실패와 건너뜀의 사유. 사유가 없는 상태이면 null 이다. */
export function reasonOf(document: DocumentRow): string | null {
  if (document.overall_status === "skipped") {
    return document.skip_reason === null
      ? "건너뛴 까닭이 기록되지 않았습니다"
      : SKIP_REASONS[document.skip_reason];
  }
  if (document.overall_status === "failed") {
    const code = document.overall_error_code;
    if (code === null) {
      return "실패한 까닭이 기록되지 않았습니다";
    }
    return messageOfCode(code) ?? `실패했습니다. 오류 코드: ${code}`;
  }
  return null;
}

/** 조각 수. 색인한 버전마다의 조각 수를 더한다. 없으면 null 이다. */
export function chunkCountOf(document: DocumentRow): number | null {
  const total = document.indexes.reduce((sum, index) => sum + index.chunk_count, 0);
  return total === 0 ? null : total;
}

const TWO = (value: number): string => String(value).padStart(2, "0");

/** `11-25 14:02` 꼴. 화면의 시간대다. */
export function shortTime(iso: string): string {
  const at = new Date(iso);
  return `${TWO(at.getMonth() + 1)}-${TWO(at.getDate())} ${TWO(at.getHours())}:${TWO(at.getMinutes())}`;
}

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "wide:table-cell wide:px-3 wide:py-1";
// 좁은 폭의 원천, 그룹, 조각은 한 줄에 쉼표로 이어 선다.
const COMMA = (
  <span aria-hidden="true" className="wide:hidden">
    ,
  </span>
);

function Actions({
  document,
  kinds,
  restoring,
  onDelete,
  onRestore,
}: Omit<DocumentTableProps, "documents"> & { readonly document: DocumentRow }) {
  const kind = kinds.get(document.source);
  if (document.overall_status === "deleted") {
    if (kind !== "push") {
      return null;
    }
    return (
      <Button
        variant="secondary"
        loading={restoring === document.id}
        // 복구하는 동안에는 다른 문서도 복구하지 않는다. 복구 진행 표시가 문서 하나의 것이라서다.
        disabled={restoring !== null && restoring !== document.id}
        aria-label={`복구 ${document.title}`}
        onClick={() => {
          onRestore(document);
        }}
      >
        복구
      </Button>
    );
  }
  if (kind === "push") {
    return (
      <Button
        variant="danger"
        aria-label={`지우기 ${document.title}`}
        onClick={() => {
          onDelete(document);
        }}
      >
        지우기
      </Button>
    );
  }
  if (kind === "pull") {
    return (
      <p className="max-w-guide-max text-small text-text-muted">
        서버 폴더의 문서는 폴더에서 파일을 지우면 다음 동기화가 지웁니다.
      </p>
    );
  }
  return null;
}

export function DocumentTable({
  documents,
  kinds,
  restoring,
  onDelete,
  onRestore,
}: DocumentTableProps) {
  return (
    <div className="overflow-x-auto rounded-l border border-border bg-bg-raised">
      <table
        role="table"
        aria-label="문서"
        className="block w-full border-collapse text-table wide:table wide:min-w-table-min"
      >
        <thead role="rowgroup" className="hidden wide:table-header-group">
          <tr role="row" className="border-b border-border bg-bg">
            <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
              제목
            </th>
            <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
              원천
            </th>
            <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
              그룹
            </th>
            <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
              상태
            </th>
            <th role="columnheader" scope="col" className={`${HEAD} text-right`}>
              조각
            </th>
            <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
              갱신
            </th>
            <th role="columnheader" scope="col" className={`${HEAD} text-left`}>
              동작
            </th>
          </tr>
        </thead>
        <tbody role="rowgroup" className="block wide:table-row-group">
          {documents.map((document) => (
            <Row
              key={document.id}
              document={document}
              kinds={kinds}
              restoring={restoring}
              onDelete={onDelete}
              onRestore={onRestore}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Cell({
  className,
  children,
}: {
  readonly className: string;
  readonly children: ReactNode;
}) {
  return (
    <td role="cell" className={className}>
      {children}
    </td>
  );
}

function Row({
  document,
  kinds,
  restoring,
  onDelete,
  onRestore,
}: Omit<DocumentTableProps, "documents"> & { readonly document: DocumentRow }) {
  const reason = reasonOf(document);
  const chunks = chunkCountOf(document);
  // 건너뛴 문서는 조각이 없는 것이 당연하므로 좁은 폭에서는 조각을 적지 않는다(보드 doc-list-m).
  const skipped = document.overall_status === "skipped";
  return (
    <tr
      role="row"
      className="flex flex-wrap items-start gap-x-1 border-b border-border px-4 py-3 last:border-b-0 wide:table-row wide:p-0"
    >
      <Cell className={`order-1 min-w-0 flex-1 pr-2 ${CELL} wide:h-row`}>
        <Link
          href={`/documents/${document.id}`}
          className="text-accent wrap-anywhere hover:text-text"
        >
          {document.title}
        </Link>
      </Cell>
      <Cell className={`order-4 text-small text-text-muted wide:text-table wide:text-text ${CELL}`}>
        <span className="font-mono text-mono wrap-anywhere">{document.source}</span>
        {COMMA}
      </Cell>
      <Cell className={`order-5 text-small text-text-muted wide:text-table wide:text-text ${CELL}`}>
        <span className="wrap-anywhere">{document.group}</span>
        {skipped ? null : COMMA}
      </Cell>
      <Cell className={`contents ${CELL}`}>
        <div className="contents wide:flex wide:flex-col wide:items-start wide:gap-1">
          <span className="order-2 flex shrink-0">
            <StateBadge state={badgeOf(document)} />
          </span>
          {/* 사유와 한 줄이 없어도 그려, 좁은 폭에서 뒤의 칸이 다음 줄에서 시작하게 한다. */}
          <div className="order-3 flex basis-full flex-col items-start gap-1 wide:basis-auto">
            {reason === null ? null : (
              <span className="pt-2 text-small text-text-muted wide:pt-0">{reason}</span>
            )}
            {document.notice === null ? null : (
              <span className={reason === null ? "pt-2 wide:pt-0" : "wide:pt-0"}>
                <DocumentNoticeLine notice={document.notice} />
              </span>
            )}
          </div>
        </div>
      </Cell>
      <Cell
        className={`order-6 text-small text-text-muted wide:text-right wide:text-table wide:text-text ${CELL} ${skipped ? "max-wide:hidden" : ""}`}
      >
        {chunks === null ? (
          <span className="text-text-muted">
            <span className="wide:hidden">조각 </span>없음
          </span>
        ) : (
          <>
            <span className="wide:hidden">조각 </span>
            <span className="font-mono text-mono">{chunks}</span>
          </>
        )}
      </Cell>
      <Cell
        className={`order-7 basis-full pt-2 text-small text-text-muted wide:text-table ${CELL}`}
      >
        <span className="wide:hidden">갱신 </span>
        <span className="font-mono text-mono whitespace-nowrap text-text-muted">
          {shortTime(document.updated_at)}
        </span>
      </Cell>
      <Cell className={`order-8 basis-full pt-2 max-wide:empty:hidden ${CELL}`}>
        <Actions
          document={document}
          kinds={kinds}
          restoring={restoring}
          onDelete={onDelete}
          onRestore={onRestore}
        />
      </Cell>
    </tr>
  );
}
