// 탭 줄(admin 명세 "화면", 보드 doc-view). 문서 화면의 왼쪽 칸이 "파싱 결과"와 "원본"을 바꿔 보이는 자리다. 이 부품은 탭 줄만 그리고
// 어느 탭을 골랐는지 받아 그리며, 누른 탭을 알리는 일만 한다. 고른 탭의 내용(`tabpanel`)은 쓰는 쪽이 그리고, 그 내용의
// `aria-labelledby` 에 `tabIdOf` 의 값을 줘서 탭과 잇는다(탭 쪽의 `aria-controls` 는 내용이 없는 자리에서 틀린 값이 되어 두지 않는다).
// 고른 탭은 아래 줄이 강조색이고 글이 진하다. 탭 사이는 좌우 화살표 키로 옮기고 Enter 나 Space 로 고른다.
import type { KeyboardEvent } from "react";

export interface TabItem {
  readonly id: string;
  readonly label: string;
  /** 이름 옆의 흐린 수. 탭의 이름에 함께 든다. */
  readonly count?: string;
}

interface TabsProps {
  /** 탭 줄의 이름. */
  readonly label: string;
  readonly tabs: readonly TabItem[];
  /** 고른 탭의 식별자. */
  readonly current: string;
  readonly onSelect: (id: string) => void;
}

/** 탭의 식별자에서 탭 요소의 `id`. */
export function tabIdOf(id: string): string {
  return `tab-${id}`;
}

export function Tabs({ label, tabs, current, onSelect }: TabsProps) {
  function move(event: KeyboardEvent<HTMLButtonElement>, index: number): void {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (step === 0) {
      return;
    }
    event.preventDefault();
    const next = tabs[(index + step + tabs.length) % tabs.length];
    if (next !== undefined) {
      onSelect(next.id);
      document.getElementById(tabIdOf(next.id))?.focus();
    }
  }

  return (
    <div
      role="tablist"
      aria-label={label}
      className="flex gap-4 border-b border-border bg-bg-raised px-4"
    >
      {tabs.map((tab, index) => {
        const selected = tab.id === current;
        return (
          <button
            key={tab.id}
            id={tabIdOf(tab.id)}
            type="button"
            role="tab"
            aria-selected={selected}
            tabIndex={selected ? 0 : -1}
            onClick={() => {
              onSelect(tab.id);
            }}
            onKeyDown={(event) => {
              move(event, index);
            }}
            className={`h-control -mb-px flex items-center border-b-2 px-1 text-body focus-visible:outline-2 focus-visible:outline-focus-ring ${
              selected
                ? "border-accent font-medium text-text"
                : "border-transparent text-text-muted hover:text-text"
            }`}
          >
            {tab.label}
            {tab.count === undefined ? null : (
              <>
                {" "}
                <span className="ml-1 font-regular text-text-muted">{tab.count}</span>
              </>
            )}
          </button>
        );
      })}
    </div>
  );
}
