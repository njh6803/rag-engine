// 토큰 행의 ⋯ 메뉴(admin 명세 "토큰", 그려 둔 보드 fx-tokens). 항목은 "회수" 하나다. 메뉴 단추 패턴은 `hooks/usePopupMenu` 를
// 따른다. 눌러 열면 첫 항목에 포커스가 가고, Esc 는 닫으며 단추로 돌아온다. 표의 테두리에 잘리지 않게
// `hooks/usePopoverPlacement` 로 화면 위에 띄운다.
import { IconButton } from "@rag-engine/ui";
import { useId } from "react";
import { usePopoverPlacement } from "../../hooks/usePopoverPlacement";
import { usePopupMenu } from "../../hooks/usePopupMenu";

interface TokenMenuProps {
  readonly name: string;
  /** 처음부터 연 채 그린다. 사진 비교의 견본이 쓴다. */
  readonly initiallyOpen?: boolean;
  readonly onRevoke: () => void;
}

export function TokenMenu({ name, initiallyOpen = false, onRevoke }: TokenMenuProps) {
  const menu = usePopupMenu({ initiallyOpen });
  const menuId = useId();
  usePopoverPlacement(menu);
  const label = `${name}의 동작`;
  return (
    <div ref={menu.rootRef} className="relative">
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
          className="m-0 flex min-w-cell-min flex-col rounded-m border border-border bg-bg-raised p-1 shadow-float"
        >
          <button
            type="button"
            role="menuitem"
            tabIndex={-1}
            onClick={() => {
              menu.choose(onRevoke);
            }}
            className="flex h-control items-center rounded-s px-3 text-left text-body text-danger hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
          >
            회수
          </button>
        </div>
      ) : null}
    </div>
  );
}
