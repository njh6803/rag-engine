// 지식베이스 줄의 ⋯ 메뉴(group-kb 명세 "화면", 그려 둔 보드 kb-list). 항목은 "수정"과 "삭제"다. "수정"은 설정을 고치는 지식베이스 하나
// 화면으로 가는 링크이고, "삭제"는 확인 창을 연다. 기본 지식베이스의 "삭제"는 눌리지 않고 그 아래에 까닭이 선다. 메뉴 단추 패턴은
// `hooks/usePopupMenu` 를 따른다. 눌러 열면 첫 항목에 포커스가 가고, Esc 는 닫으며 단추로 돌아온다.
import { IconButton } from "@rag-engine/ui";
import Link from "next/link";
import { useId } from "react";
import { knowledgeBaseHref } from "../../format/knowledgeBases";
import { usePopupMenu } from "../../hooks/usePopupMenu";

interface KnowledgeBaseMenuProps {
  readonly id: string;
  readonly name: string;
  /** 기본 지식베이스다. 삭제 항목이 꺼진다. */
  readonly isDefault: boolean;
  /** 메뉴를 단추 위로 연다. 표의 마지막 줄이면 참이다(표를 감싼 영역이 넘친 것을 가려 아래로 열면 세로 막대가 생긴다). */
  readonly above: boolean;
  /** 처음부터 연 채 그린다. 사진 비교의 견본이 쓴다. */
  readonly initiallyOpen?: boolean;
  readonly onDelete: () => void;
}

const ITEM =
  "flex h-control items-center rounded-s px-3 text-left text-body focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

export function KnowledgeBaseMenu({
  id,
  name,
  isDefault,
  above,
  initiallyOpen = false,
  onDelete,
}: KnowledgeBaseMenuProps) {
  const menu = usePopupMenu({ initiallyOpen });
  const menuId = useId();
  const label = `${name} 메뉴`;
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
          className={`absolute right-0 z-10 flex min-w-cell-max flex-col rounded-m border border-border bg-bg-raised p-1 text-left shadow-float ${above ? "bottom-full" : "top-full mt-1"}`}
        >
          <Link
            href={knowledgeBaseHref(id)}
            role="menuitem"
            tabIndex={-1}
            className={`${ITEM} text-text hover:bg-bg-hover`}
          >
            수정
          </Link>
          <div role="separator" className="my-1 h-px bg-border" />
          {isDefault ? (
            <>
              <button
                type="button"
                role="menuitem"
                aria-disabled="true"
                disabled
                className={`${ITEM} cursor-not-allowed text-text-disabled`}
              >
                삭제
              </button>
              <p className="px-3 pb-2 text-small text-text-muted">
                기본 지식베이스는 삭제할 수 없습니다
              </p>
            </>
          ) : (
            <button
              type="button"
              role="menuitem"
              tabIndex={-1}
              onClick={() => {
                menu.choose(onDelete);
              }}
              className={`${ITEM} text-danger hover:bg-bg-hover`}
            >
              삭제
            </button>
          )}
        </div>
      ) : null}
    </div>
  );
}
