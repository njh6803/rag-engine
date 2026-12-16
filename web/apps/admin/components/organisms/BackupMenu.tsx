// 백업 줄과 예약 줄 끝의 ⋯ 메뉴(진단 묶음 줄의 "삭제" 메뉴도 이 부품을 쓴다.backup-upgrade 명세 "화면", 그려 둔 보드 bk). 백업 줄의 항목은 "삭제" 하나이고, 예약 줄에는 그 앞에
// "수정"과 구분선이 선다(`onEdit`, 티켓 14). 메뉴 단추 패턴은 `hooks/usePopupMenu` 를 따른다. 눌러 열면 첫 항목에 포커스가
// 가고, Esc 는 닫으며 단추로 돌아온다. 만드는 중인 백업의 줄에는 이 메뉴가 없다(그 줄을 그리는 쪽이 메뉴를 세우지 않는다).
import { IconButton } from "@rag-engine/ui";
import { useId } from "react";
import { usePopupMenu } from "../../hooks/usePopupMenu";

interface BackupMenuProps {
  /** 단추의 이름. 어느 백업의 동작인지 알리도록 생성 시각이 든다. */
  readonly label: string;
  /**
   * 메뉴를 단추 위로 연다. 표의 마지막 줄이면 참이다. 표를 감싼 영역이 넘친 것을 가려 밀리게 하므로(`ScrollRegion`), 아래로 열면
   * 영역 안에 세로 막대가 생긴다(토큰 표와 같다).
   */
  readonly above: boolean;
  /** 처음부터 연 채 그린다. 사진 비교의 견본이 쓴다. */
  readonly initiallyOpen?: boolean;
  /** 있으면 "삭제" 앞에 "수정"이 선다(예약 표). 백업 줄에는 수정이 없다. */
  readonly onEdit?: () => void;
  readonly onDelete: () => void;
}

export function BackupMenu({
  label,
  above,
  initiallyOpen = false,
  onEdit,
  onDelete,
}: BackupMenuProps) {
  const menu = usePopupMenu({ initiallyOpen });
  const menuId = useId();
  return (
    <div ref={menu.rootRef} className="relative">
      <IconButton
        ref={menu.triggerRef}
        icon="ellipsis"
        label={label}
        size="s"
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
          className={`absolute right-0 z-10 flex min-w-cell-min flex-col rounded-m border border-border bg-bg-raised p-1 shadow-float ${above ? "bottom-full" : "top-full mt-1"}`}
        >
          {onEdit === undefined ? null : (
            <>
              <button
                type="button"
                role="menuitem"
                tabIndex={-1}
                onClick={() => {
                  menu.choose(onEdit);
                }}
                className="flex h-control items-center rounded-s px-3 text-left text-body text-text hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
              >
                수정
              </button>
              <div role="separator" className="my-1 h-px bg-border" />
            </>
          )}
          <button
            type="button"
            role="menuitem"
            tabIndex={-1}
            onClick={() => {
              menu.choose(onDelete);
            }}
            className="flex h-control items-center rounded-s px-3 text-left text-body text-danger hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
          >
            삭제
          </button>
        </div>
      ) : null}
    </div>
  );
}
