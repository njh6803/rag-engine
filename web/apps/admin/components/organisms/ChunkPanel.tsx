"use client";

// 문서 하나의 오른쪽 칸(admin 명세 "화면", 그려 둔 보드 doc-view). 그 문서의 조각 목록이다. 머리에 "조각 86", 아래에 조각마다 번호,
// 근거 위치 한 줄(`12쪽, 3. 점검 주기 > 3.2 월간 점검, 표`), 두 줄로 줄인 글이고, 고른 조각은 왼쪽에 강조색 줄과 고른 바탕, 확인
// 표시가 붙는다. 맨 아래에 범위 넘기기("39–43 / 86")다. 조각을 누르거나 키보드(Enter, Space)로 고르면 그 조각을 알린다. 위아래
// 화살표로 이웃 조각에 초점을 옮긴다. 서버가 준 글은 글자로만 그린다.
import { Icon } from "@rag-engine/ui";
import type { KeyboardEvent, ReactNode } from "react";
import type { ChunkRow } from "../../api/documents/view";
import { chunkNumber, locationLine } from "../../format/documents";
import { RangeNav } from "../molecules/RangeNav";

interface ChunkPanelProps {
  /** 지금 쪽의 조각. 아직 읽지 못했으면 null 이다. */
  readonly chunks: readonly ChunkRow[] | null;
  /** 그 버전의 조각 전체 수. */
  readonly total: number;
  /** 고른 조각의 식별자. 고르지 않았으면 null 이다. 지금 쪽에 없는 조각일 수도 있다. */
  readonly selectedId: string | null;
  /** 읽는 중이다. `chunks` 가 null 일 때 읽는 중인지 읽지 못한 것인지를 가른다. */
  readonly reading: boolean;
  /** 조각이 하나도 없을 때 그 까닭. */
  readonly emptyMessage: string;
  /** 읽지 못했다는 알림. */
  readonly notice: ReactNode;
  readonly canPrevious: boolean;
  readonly canNext: boolean;
  readonly busy: boolean;
  readonly onSelect: (chunk: ChunkRow) => void;
  readonly onPrevious: () => void;
  readonly onNext: () => void;
  /** 조각을 읽을 지식베이스를 고르는 칸. 문서가 지식베이스 둘 이상에 든 때만 넘기고, 머리 아래에 선다. */
  readonly picker?: ReactNode;
}

/** 위아래 화살표로 이웃 조각에 초점을 옮기고, Enter 와 Space 로 고른다. */
function handleKey(event: KeyboardEvent<HTMLLIElement>, select: () => void): void {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    select();
    return;
  }
  const neighbor =
    event.key === "ArrowDown"
      ? event.currentTarget.nextElementSibling
      : event.key === "ArrowUp"
        ? event.currentTarget.previousElementSibling
        : null;
  if (neighbor instanceof HTMLElement) {
    event.preventDefault();
    neighbor.focus();
  }
}

export function ChunkPanel({
  chunks,
  total,
  selectedId,
  reading,
  emptyMessage,
  notice,
  canPrevious,
  canNext,
  busy,
  onSelect,
  onPrevious,
  onNext,
  picker,
}: ChunkPanelProps) {
  const first = chunks?.at(0);
  const last = chunks?.at(-1);
  // 고른 조각이 이 쪽에 없으면 첫 조각이 탭 순서를 받는다. 목록에는 탭 자리가 하나만 있다.
  const focusId =
    chunks?.some((chunk) => chunk.id === selectedId) === true ? selectedId : first?.id;

  return (
    <section
      aria-labelledby="chunks-title"
      className="flex min-w-0 flex-col overflow-hidden rounded-l border border-border bg-bg-raised wide:flex-2"
    >
      <div className="flex min-h-control items-center justify-between gap-2 bg-bg px-4 py-2">
        <h2 id="chunks-title" className="shrink-0 text-body font-semibold whitespace-nowrap">
          {chunks === null ? "조각" : `조각 ${String(total)}`}
        </h2>
        {chunks !== null && chunks.length > 0 ? (
          <span className="text-small text-text-muted">고르면 왼쪽이 그 자리로 갑니다</span>
        ) : null}
      </div>
      {picker === undefined ? null : <div className="px-4 py-3">{picker}</div>}
      {notice === null ? null : <div className="px-4 py-3">{notice}</div>}
      {chunks === null ? (
        reading ? (
          <p className="px-4 py-3 text-body text-text-muted">조각을 읽는 중입니다.</p>
        ) : null
      ) : chunks.length === 0 ? (
        <p className="px-4 py-3 text-body text-text-muted">{emptyMessage}</p>
      ) : (
        <ul role="listbox" aria-label="조각" className="flex flex-col border-t border-border">
          {chunks.map((chunk) => {
            const selected = chunk.id === selectedId;
            const line = locationLine(chunk.location);
            return (
              <li
                key={chunk.id}
                role="option"
                aria-selected={selected}
                tabIndex={chunk.id === focusId ? 0 : -1}
                onClick={() => {
                  onSelect(chunk);
                }}
                onKeyDown={(event) => {
                  handleKey(event, () => {
                    onSelect(chunk);
                  });
                }}
                className={`flex cursor-pointer flex-col gap-1 border-b border-l-2 border-border px-4 py-3 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus-ring ${
                  selected ? "border-l-accent bg-bg-selected" : "border-l-transparent hover:bg-bg"
                }`}
              >
                <div className="flex items-center gap-2 text-small">
                  <span className={`font-mono text-mono ${selected ? "font-medium" : ""}`}>
                    {chunkNumber(chunk)}
                  </span>
                  {line === "" ? null : (
                    <span className="min-w-0 text-text-muted wrap-anywhere">{line}</span>
                  )}
                  {selected ? (
                    <span className="ml-auto shrink-0 text-accent">
                      <Icon name="check" size="14" label="고른 조각" />
                    </span>
                  ) : null}
                </div>
                <p className="line-clamp-2 text-small wrap-anywhere">{chunk.text}</p>
              </li>
            );
          })}
        </ul>
      )}
      {first === undefined || last === undefined ? null : (
        <div className="border-t border-border px-4 py-3">
          <RangeNav
            label="조각 쪽 넘기기"
            from={chunkNumber(first)}
            to={chunkNumber(last)}
            total={total}
            canPrevious={canPrevious}
            canNext={canNext}
            busy={busy}
            onPrevious={onPrevious}
            onNext={onNext}
          />
        </div>
      )}
    </section>
  );
}
