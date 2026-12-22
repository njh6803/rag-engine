// 원천 화면의 ⋯ 메뉴(admin 명세 "화면", 그려 둔 보드 src-detail). 항목은 "지우기" 하나다(그려 둔 보드는 "연결 확인"도 이 메뉴에 그렸지만
// 연결 확인은 설정 탭과 원천 만들기 화면의 단추가 맡는다). 메뉴 단추 패턴은 `hooks/usePopupMenu` 를 따른다. 눌러 열면 첫 항목에 포커스가 가고, Esc 는 닫으며 단추로
// 돌아온다. 지울 수 없는 때(지우는 작업이 도는 중)에는 항목이 `aria-disabled` 다.
import { IconButton } from "@rag-engine/ui";
import { useId } from "react";
import { usePopupMenu } from "../../hooks/usePopupMenu";

interface SourceMenuProps {
  readonly name: string;
  /** 지울 수 없는가. 지우거나 복구하거나 그룹을 옮기는 작업이 돌고 있다. */
  readonly disabled: boolean;
  readonly onDelete: () => void;
}

export function SourceMenu({ name, disabled, onDelete }: SourceMenuProps) {
  const menu = usePopupMenu({});
  const menuId = useId();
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
          className="absolute top-full right-0 z-10 mt-1 flex min-w-cell-min flex-col rounded-m border border-border bg-bg-raised p-1 shadow-float"
        >
          <button
            type="button"
            role="menuitem"
            tabIndex={-1}
            aria-disabled={disabled}
            onClick={() => {
              if (!disabled) {
                menu.choose(onDelete);
              }
            }}
            className={`flex h-control items-center rounded-s px-3 text-left text-body focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring ${disabled ? "cursor-not-allowed text-text-disabled" : "text-danger hover:bg-bg-hover"}`}
          >
            지우기
          </button>
        </div>
      ) : null}
    </div>
  );
}
