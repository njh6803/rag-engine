// 검색 평가 화면의 ⋯ 메뉴(eval-screen 명세 "화면", 그려 둔 보드 eval-sets, set). 평가 세트의 줄, 세트 화면의 머리, 질의의 줄, 평가
// 실행의 머리와 줄이 항목만 달리해 함께 쓴다. 메뉴 단추 패턴은 `hooks/usePopupMenu` 를 따르고, 표의 테두리나 화면 밖으로 잘리지 않게
// `hooks/usePopoverPlacement` 로 화면 위에 띄운다.

import { IconButton } from "@rag-engine/ui";
import { useId } from "react";
import { usePopoverPlacement } from "../../hooks/usePopoverPlacement";
import { usePopupMenu } from "../../hooks/usePopupMenu";

export interface MenuItem {
  readonly label: string;
  /** 지우는 일이다. 위에 가름선을 두고 위험 색으로 쓴다. */
  readonly danger?: boolean;
  readonly onSelect: () => void;
}

interface EvaluationMenuProps {
  /** 단추와 메뉴의 이름. */
  readonly label: string;
  readonly items: readonly MenuItem[];
  /** 처음부터 연 채 그린다. 사진 비교의 견본이 쓴다. */
  readonly initiallyOpen?: boolean;
}

const ITEM =
  "flex h-control items-center whitespace-nowrap rounded-s px-3 text-left text-body hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

export function EvaluationMenu({ label, items, initiallyOpen = false }: EvaluationMenuProps) {
  const menu = usePopupMenu({ initiallyOpen });
  const menuId = useId();
  usePopoverPlacement(menu);
  return (
    <div ref={menu.rootRef} className="relative inline-flex">
      <IconButton
        ref={menu.triggerRef}
        icon="ellipsis"
        label={label}
        variant="secondary"
        aria-haspopup="menu"
        aria-expanded={menu.open}
        aria-controls={menu.open ? menuId : undefined}
        onClick={menu.toggle}
      />
      {menu.open ? (
        <div
          ref={menu.menuRef}
          id={menuId}
          role="menu"
          aria-label={label}
          onKeyDown={menu.onMenuKeyDown}
          className="m-0 flex min-w-cell-min flex-col rounded-m border border-border bg-bg-raised p-1 text-left shadow-float"
        >
          {items.map((item, index) => (
            <div key={item.label} role="none" className="flex flex-col">
              {item.danger === true && index > 0 ? (
                <div role="separator" className="my-1 h-px bg-border" />
              ) : null}
              <button
                type="button"
                role="menuitem"
                tabIndex={-1}
                onClick={() => {
                  menu.choose(item.onSelect);
                }}
                className={`${ITEM} ${item.danger === true ? "text-danger" : "text-text"}`}
              >
                {item.label}
              </button>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
