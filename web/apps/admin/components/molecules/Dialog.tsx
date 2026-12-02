// 확인 창(admin 명세 "화면", 그려 둔 보드 src-cancel, src-delete, src-sync). 브라우저의 `<dialog>` 를 모달로 연다. 뒤 화면은
// 흐려지고 누를 수 없으며, 포커스는 창 안에 갇히고, Esc 는 `onClose` 를 불러 쓰는 쪽이 창을 치우게 한다(브라우저가 닫게 두지 않는다). 창은 열려 있는 동안만 그려지므로 쓰는 쪽이
// 열 때 세우고 닫을 때 치운다. 창이 닫히면 포커스를 열기 전에 있던 단추로 돌린다.
//
// 모양은 보드대로 폭 480px 이하의 카드 하나다. 제목, 본문, 위쪽 선 아래에 오른쪽으로 모은 단추들이 위에서 아래로 선다. jsdom 에는
// `showModal` 이 없어, 없으면 `open` 속성만 달아 그린다(시험이 보는 것은 창의 이름과 안의 글, 단추다).
import { type ReactNode, useEffect, useId, useRef } from "react";

interface DialogProps {
  /** 창의 이름이자 맨 위 제목. */
  readonly title: ReactNode;
  readonly children: ReactNode;
  /** 맨 아래 단추들. 취소 쪽이 먼저고 일을 일으키는 단추가 뒤다. */
  readonly actions: ReactNode;
  /** Esc 로 닫으려 할 때 부른다. 쓰는 쪽이 창을 치운다. */
  readonly onClose: () => void;
}

export function Dialog({ title, children, actions, onClose }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (dialog === null) {
      return undefined;
    }
    const opener = document.activeElement;
    // jsdom 에는 `showModal` 이 없다. 타입은 늘 있다고 하므로 속성을 읽어 가른다.
    if ("showModal" in dialog && typeof dialog.showModal === "function") {
      dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }
    return () => {
      if (opener instanceof HTMLElement) {
        opener.focus();
      }
    };
  }, []);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onCancel={(event) => {
        // 브라우저가 알아서 닫지 않게 하고 쓰는 쪽이 치우게 한다(요청이 가는 동안은 쓰는 쪽이 닫지 않는다).
        event.preventDefault();
        onClose();
      }}
      className="m-auto flex w-full max-w-panel flex-col break-keep gap-6 rounded-l border border-border bg-bg-raised p-6 text-text shadow-float backdrop:bg-text/32"
    >
      <h2 id={titleId} className="text-body font-semibold wrap-anywhere">
        {title}
      </h2>
      {children}
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-4">
        {actions}
      </div>
    </dialog>
  );
}
