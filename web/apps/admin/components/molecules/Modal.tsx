"use client";

// 모달 창(admin 명세 "화면", 보드 doc-upload, doc-delete). 화면 위에 뜨는 창 하나다. 뒤 화면은 어두운 막(글자색의 32%)이 덮고,
// 창은 `role="dialog"` 에 `aria-modal` 이며 제목이 이름이다. 열리면 창으로 포커스가 들어가고 Tab 은 창 안에서만 돈다. Esc 와
// 오른쪽 위의 닫기가 닫는다. 닫으면 열기 전에 포커스가 있던 곳으로 돌아간다. 막을 눌러서는 닫지 않고(올리는 도중 실수로 누르면
// 올리기가 끊긴다) 포커스도 창에 그대로 둔다.
import { IconButton } from "@rag-engine/ui";
import { type KeyboardEvent, type ReactNode, useEffect, useId, useRef } from "react";

interface ModalProps {
  readonly title: string;
  readonly onClose: () => void;
  readonly children: ReactNode;
}

const FOCUSABLE =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function Modal({ title, onClose, children }: ModalProps) {
  const titleId = useId();
  const dialog = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const before = document.activeElement;
    dialog.current?.focus();
    return () => {
      if (before instanceof HTMLElement) {
        before.focus();
      }
    };
  }, []);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>): void {
    if (event.key === "Escape") {
      event.stopPropagation();
      onClose();
      return;
    }
    if (event.key !== "Tab" || dialog.current === null) {
      return;
    }
    // 선택자는 `tabindex="-1"` 인 입력(올리기 창의 숨긴 파일 칸)도 잡는다. 그 칸은 Tab 이 닿지 않으므로 처음과 끝 후보에서 뺀다.
    const inside = [...dialog.current.querySelectorAll<HTMLElement>(FOCUSABLE)].filter(
      (element) => element.tabIndex >= 0,
    );
    const first = inside[0];
    const last = inside[inside.length - 1];
    if (first === undefined || last === undefined) {
      event.preventDefault();
      return;
    }
    const active = document.activeElement;
    if (event.shiftKey && (active === first || active === dialog.current)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-text/32 p-4"
      onMouseDown={(event) => {
        // 막을 눌러도 포커스가 창에서 본문으로 빠지지 않게 한다. 빠지면 Esc 가 들리지 않고 Tab 이 뒤 화면을 돈다.
        if (event.target === event.currentTarget) {
          event.preventDefault();
        }
      }}
    >
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        onKeyDown={onKeyDown}
        className="flex max-h-full w-full max-w-panel flex-col gap-4 overflow-y-auto rounded-l border border-border bg-bg-raised p-6 text-text shadow-float focus:outline-none"
      >
        <div className="flex items-center justify-between gap-2">
          <h2 id={titleId} className="min-w-0 text-body font-semibold wrap-anywhere">
            {title}
          </h2>
          <IconButton icon="x" label="닫기" size="s" onClick={onClose} />
        </div>
        {children}
      </div>
    </div>
  );
}
