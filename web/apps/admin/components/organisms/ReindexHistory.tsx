"use client";

// 지난 재색인의 기록을 접었다 펼치는 상자(qdrant-search 명세 "화면: 지식베이스", 그려 둔 보드 9b `kb-ok`, 10d `kb-page-m`).
// 처음에는 접혀 있다. 표의 열은 색인 버전, 시작, 끝, 까닭, 결과이고, 폭이 좁으면 재색인마다 결과, 까닭과 색인 버전, 시작과 끝이
// 한 묶음으로 선다. 같은 요소를 CSS 로만 다시 늘어놓으므로 DOM 은 하나다. 표의 뜻이 CSS 에 흔들리지 않게 역할(role)을 적는다.
import { Icon } from "@rag-engine/ui";
import { useState } from "react";
import type { ReindexRow, ResultTone } from "../../format/reindexHistory";

const HEAD = "h-row whitespace-nowrap px-3 text-left text-small font-medium text-text-muted";
const CELL = "wide:table-cell wide:h-row wide:px-3 wide:py-1";
const NARROW_SMALL = "text-small text-text-muted wide:text-table wide:text-text";

/** 재색인 결과의 아이콘과 글. 기록이 없으면 아이콘 없이 글만 선다. */
export function ResultText({ text, tone }: { readonly text: string; readonly tone: ResultTone }) {
  return (
    <span className="flex items-center gap-1">
      {tone === "none" ? null : (
        <span
          className={`inline-flex shrink-0 ${tone === "success" ? "text-success" : "text-danger"}`}
        >
          <Icon name={tone === "success" ? "circle-check" : "circle-x"} size="14" />
        </span>
      )}
      <span>{text}</span>
    </span>
  );
}

interface ReindexHistoryProps {
  /** 최근 것부터. 비어 있으면 상자가 서지 않는다. */
  readonly rows: readonly ReindexRow[];
  /** 펼친 채 그린다. 펼친 모양을 사진에 남기려는 견본이 args 로 준다. 화면(pages)은 쓰지 않는다. */
  readonly initiallyOpen?: boolean;
}

export function ReindexHistory({ rows, initiallyOpen = false }: ReindexHistoryProps) {
  const [open, setOpen] = useState(initiallyOpen);
  if (rows.length === 0) {
    return null;
  }
  return (
    <div className="rounded-l border border-border bg-bg-raised">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => {
          setOpen(!open);
        }}
        className="flex min-h-control w-full cursor-pointer items-center gap-2 rounded-l px-4 py-1 text-left text-body focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
      >
        <span className="font-medium">재색인 기록</span>
        <span className="text-small text-text-muted">
          <span className="font-mono text-mono">{rows.length}</span>건
        </span>
        <span className={`ml-auto inline-flex text-text-muted ${open ? "rotate-180" : ""}`}>
          <Icon name="chevron-down" size="16" />
        </span>
      </button>
      {open ? (
        <div className="border-t border-border">
          <table
            role="table"
            aria-label="재색인 기록"
            className="block w-full border-collapse text-table wide:table"
          >
            <thead
              role="rowgroup"
              className="hidden border-b border-border bg-bg wide:table-header-group"
            >
              <tr role="row">
                <th role="columnheader" scope="col" className={HEAD}>
                  색인 버전
                </th>
                <th role="columnheader" scope="col" className={HEAD}>
                  시작
                </th>
                <th role="columnheader" scope="col" className={HEAD}>
                  끝
                </th>
                <th role="columnheader" scope="col" className={HEAD}>
                  까닭
                </th>
                <th role="columnheader" scope="col" className={HEAD}>
                  결과
                </th>
              </tr>
            </thead>
            <tbody role="rowgroup" className="block wide:table-row-group">
              {rows.map((row) => (
                <Row key={row.id} row={row} />
              ))}
            </tbody>
          </table>
          <p className="border-t border-border px-4 py-3 text-small text-text-muted">
            결과는 재색인이 끝난 때의 것입니다. 그 뒤에 문서를 다시 수집해도 바뀌지 않습니다.
          </p>
        </div>
      ) : null}
    </div>
  );
}

function Row({ row }: { readonly row: ReindexRow }) {
  const finished = row.finishedAt;
  return (
    <tr
      role="row"
      className="flex flex-wrap gap-x-1 border-b border-border px-4 py-3 last:border-b-0 wide:table-row wide:p-0"
    >
      <td role="cell" className={`max-wide:hidden ${CELL}`}>
        <span className="font-mono text-mono">{row.number}</span>
      </td>
      <td role="cell" className={`order-3 ${NARROW_SMALL} ${CELL}`}>
        <span className="font-mono text-mono">{row.startedAt}</span>
        <span className="wide:hidden">{finished === null ? "에 시작" : "에 시작해"}</span>
      </td>
      <td
        role="cell"
        className={`order-4 ${NARROW_SMALL} ${CELL} ${finished === null ? "max-wide:hidden" : ""}`}
      >
        {finished === null ? (
          "-"
        ) : (
          <>
            <span className="font-mono text-mono">{finished}</span>
            <span className="wide:hidden">에 끝남</span>
          </>
        )}
      </td>
      <td role="cell" className={`order-2 w-full ${NARROW_SMALL} ${CELL} wide:w-auto`}>
        {row.reasons ?? <span className="max-wide:hidden">-</span>}
        <span className="wide:hidden">
          {row.reasons === null ? "" : ", "}색인 버전 {row.number}
        </span>
      </td>
      <td role="cell" className={`order-1 w-full ${CELL} wide:w-auto`}>
        <ResultText text={row.result} tone={row.tone} />
      </td>
    </tr>
  );
}
