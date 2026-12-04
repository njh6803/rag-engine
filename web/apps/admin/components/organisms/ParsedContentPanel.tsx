"use client";

// 문서 하나의 왼쪽 칸(admin 명세 "화면", 그려 둔 보드 doc-view). 탭 줄("파싱 결과", 원본이 있는 문서에는 "원본"도)과 그 아래 탭의
// 내용이다. "원본" 탭의 내용(`original`)은 쪽에서 받아 그대로 둔다(이 부품은 원본의 요청과 뷰어를 모른다). 파싱 결과 탭은 파서가 낸
// 블록을 종류대로 그린다.
// 제목은 수준대로 제목으로, 문단은 문단으로, 목록 항목은 목록으로, 표는 첫 행을 머리로 둔 표로 그린다. 쪽이 바뀌는 곳에는 흐린
// 글로 "12쪽"을 둔다. 고른 조각이 덮는 블록(`selection.range`, 양 끝 포함)은 강조색 테두리와 고른 바탕으로 칠하고, 첫 블록에 "조각 N"
// 표지를 붙이며, 칠한 자리가 보이도록 칸을 옮긴다. 서버가 준 글은 글자로만 그린다.
//
// 블록은 한 토막(`size` 개, 화면은 `CONTENT_WINDOW`)씩 받는다. 토막이 둘 이상이면 아래에 범위 넘기기를 둔다. 새 토막을 읽는 동안
// (`blocks` 가 null)에도 범위 넘기기는 남는다. 이 부품은 요청을 모르고, 받은 블록과 토막의 자리를 그린다.
import { type ReactNode, type RefObject, useEffect, useRef } from "react";
import type { BlockRow } from "../../api/documents/view";
import { RangeNav } from "../molecules/RangeNav";
import { tabIdOf, Tabs } from "../molecules/Tabs";

/** 탭의 식별자. 파싱 결과와 원본이다. */
export type DocumentTab = "parsed" | "original";

const PARSED: DocumentTab = "parsed";
const ORIGINAL: DocumentTab = "original";

/** 파싱 결과에서 칠할 자리. `serial` 은 조각을 누를 때마다 하나씩 커져, 같은 조각을 다시 눌러도 그 자리로 다시 옮기게 한다. */
export interface Selection {
  readonly serial: number;
  /** 조각 번호(1부터). */
  readonly number: number;
  /** 덮은 블록 순번의 처음과 끝(0부터, 양 끝 포함). */
  readonly range: readonly [number, number];
}

interface ParsedContentPanelProps {
  /** 지금 토막의 블록. 아직 읽지 못했으면 null 이다. */
  readonly blocks: readonly BlockRow[] | null;
  /** 블록 전체 수. */
  readonly total: number;
  /** 지금 토막이 시작하는 블록 순번(0부터). */
  readonly start: number;
  /** 한 토막의 블록 수. */
  readonly size: number;
  readonly selection: Selection | null;
  /** 읽는 중이다. `blocks` 가 null 일 때 읽는 중인지 읽지 못한 것인지를 가른다. */
  readonly reading: boolean;
  /** 블록이 하나도 없을 때 그 까닭. */
  readonly emptyMessage: string;
  /** 읽지 못했다는 알림. */
  readonly notice: ReactNode;
  readonly busy: boolean;
  readonly onWindowChange: (start: number) => void;
  /** 고른 탭. */
  readonly tab: DocumentTab;
  readonly onTabChange: (tab: DocumentTab) => void;
  /** 원본 탭의 안. null 이면 이 문서에는 원본 탭을 두지 않는다(임시 삭제한 가져온 문서). */
  readonly original: ReactNode;
}

const HEADINGS = ["h2", "h3", "h4", "h5", "h6"] as const;

/** 화면의 제목 단계(`h1` 은 문서 제목이라 `h2` 부터다). 제목 블록의 수준 1이 `h2` 이고, 앞 제목보다 둘 이상 깊어지지 않게 누른다. */
function rankOf(block: BlockRow, previous: number): number {
  return Math.min(Math.max(block.level ?? 1, 1) + 1, previous + 1, HEADINGS.length + 1);
}

function HeadingBlock({ text, rank }: { readonly text: string; readonly rank: number }) {
  const Tag = HEADINGS[rank - 2] ?? "h2";
  return (
    <Tag className={`text-body wrap-anywhere ${rank === 2 ? "font-semibold" : "font-medium"}`}>
      {text}
    </Tag>
  );
}

const CELL = "px-2 py-1 text-left align-top wrap-anywhere";

/** 표 블록의 글은 행마다 한 줄이고 칸은 ` | ` 로 이어 있다. 첫 행이 머리다. */
function TableBlock({ text }: { readonly text: string }) {
  const [head = [], ...rest] = text.split("\n").map((row) => row.split(" | "));
  return (
    <table aria-label="표" className="w-full table-fixed border-collapse text-table">
      <thead>
        <tr className="border-b border-border">
          {head.map((cell, index) => (
            <th key={index} scope="col" className={`${CELL} text-small font-medium`}>
              {cell}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rest.map((row, rowIndex) => (
          <tr key={rowIndex} className="border-b border-border last:border-b-0">
            {row.map((cell, index) => (
              <td key={index} className={CELL}>
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function BlockBody({ block, rank }: { readonly block: BlockRow; readonly rank: number }) {
  switch (block.kind) {
    case "heading":
      return <HeadingBlock text={block.text} rank={rank} />;
    case "table":
      return <TableBlock text={block.text} />;
    case "list_item":
      return (
        <ul className="list-disc pl-6">
          <li className="wrap-anywhere">{block.text}</li>
        </ul>
      );
    case "paragraph":
      return <p className="whitespace-pre-wrap wrap-anywhere">{block.text}</p>;
  }
}

function inRange(block: BlockRow, selection: Selection | null): boolean {
  return (
    selection !== null && block.ordinal >= selection.range[0] && block.ordinal <= selection.range[1]
  );
}

function Blocks({
  blocks,
  selection,
  firstPainted,
}: {
  readonly blocks: readonly BlockRow[];
  readonly selection: Selection | null;
  readonly firstPainted: RefObject<HTMLDivElement | null>;
}) {
  let page: number | null = null;
  let markedFirst = false;
  // 지금까지 그린 가장 깊은 제목 단계가 아니라 바로 앞 제목의 단계다. 첫 제목은 `h1` 바로 아래라 `h2` 까지만 갈 수 있다.
  let rank = 1;
  return blocks.map((block) => {
    if (block.kind === "heading") {
      rank = rankOf(block, rank);
    }
    const showPage = block.page !== null && block.page !== page;
    if (block.page !== null) {
      page = block.page;
    }
    const painted = inRange(block, selection);
    const first = painted && !markedFirst;
    if (painted) {
      markedFirst = true;
    }
    return (
      <div key={block.ordinal} className="flex flex-col gap-3">
        {showPage ? (
          <p className="text-small text-text-muted">{`${String(block.page)}쪽`}</p>
        ) : null}
        <div
          ref={first ? firstPainted : undefined}
          aria-current={painted ? "location" : undefined}
          className={
            painted
              ? // 첫 칠한 블록은 윗줄에 조각 표지가 앉으므로 글이 표지와 겹치지 않게 위를 더 비운다.
                `relative rounded-s border-l-2 border-accent bg-bg-selected px-3 pb-3 ${first ? "pt-6" : "pt-3"}`
              : undefined
          }
        >
          {first && selection !== null ? (
            <span className="absolute top-1 right-2 font-mono text-badge text-text-muted">
              {`조각 ${String(selection.number)}`}
            </span>
          ) : null}
          <BlockBody block={block} rank={rank} />
        </div>
      </div>
    );
  });
}

export function ParsedContentPanel({
  blocks,
  total,
  start,
  size,
  selection,
  reading,
  emptyMessage,
  notice,
  busy,
  onWindowChange,
  tab,
  onTabChange,
  original,
}: ParsedContentPanelProps) {
  const firstPainted = useRef<HTMLDivElement>(null);
  // 마지막으로 옮겨 간 조각 누름의 차례. 다시 읽어 블록이 새로 와도 사람이 옮겨 둔 자리를 되돌리지 않으려는 것이다. 칠한 자리가
  // 화면에서 사라지면(다른 토막으로 넘기면) 비워, 그 토막으로 돌아올 때 다시 옮긴다.
  const movedFor = useRef<number | null>(null);
  useEffect(() => {
    const target = firstPainted.current;
    if (selection === null || target === null) {
      movedFor.current = null;
      return;
    }
    if (movedFor.current !== selection.serial) {
      movedFor.current = selection.serial;
      target.scrollIntoView({ block: "center" });
    }
  }, [selection, blocks]);

  // 원본 탭이 없는 문서(`original` 이 null)에서는 어떤 값이 와도 파싱 결과를 보인다.
  const current: DocumentTab = original === null ? PARSED : tab;
  const tabs = [
    { id: PARSED, label: "파싱 결과" },
    ...(original === null ? [] : [{ id: ORIGINAL, label: "원본" }]),
  ];

  return (
    <section
      aria-label="문서 내용"
      className="flex min-w-0 flex-col overflow-hidden rounded-l border border-border bg-bg-raised wide:flex-3"
    >
      <Tabs
        label="문서 보기"
        tabs={tabs}
        current={current}
        onSelect={(id) => {
          onTabChange(id === ORIGINAL ? ORIGINAL : PARSED);
        }}
      />
      {current === ORIGINAL ? (
        <div
          role="tabpanel"
          aria-labelledby={tabIdOf(ORIGINAL)}
          tabIndex={0}
          className="text-body focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus-ring"
        >
          {original}
        </div>
      ) : (
        <div
          role="tabpanel"
          aria-labelledby={tabIdOf(PARSED)}
          tabIndex={0}
          className="flex max-h-pane-max flex-col gap-3 overflow-y-auto px-6 py-4 text-body focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus-ring"
        >
          {notice}
          {blocks === null ? (
            reading ? (
              <p className="text-body text-text-muted">파싱 결과를 읽는 중입니다.</p>
            ) : null
          ) : blocks.length === 0 ? (
            <p className="text-body text-text-muted">
              {total === 0 ? emptyMessage : "이 토막에는 블록이 없습니다. 이전으로 돌아가세요."}
            </p>
          ) : (
            <Blocks blocks={blocks} selection={selection} firstPainted={firstPainted} />
          )}
        </div>
      )}
      {current === PARSED && total > size ? (
        <div className="border-t border-border px-4 py-3">
          <RangeNav
            label="파싱 결과 넘기기"
            from={start + 1}
            to={start + (blocks?.length ?? Math.min(size, Math.max(total - start, 0)))}
            total={total}
            canPrevious={start > 0}
            canNext={start + size < total}
            busy={busy}
            onPrevious={() => {
              onWindowChange(Math.max(0, start - size));
            }}
            onNext={() => {
              onWindowChange(start + size);
            }}
          />
        </div>
      ) : null}
    </section>
  );
}
