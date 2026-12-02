// 로그인한 계정의 자리와 그 메뉴(admin 명세 "화면", 보드 cmp-account, fx-account-menu). 틀(AdminFrame)의 `account` 슬롯에 든다.
// 넓은 폭(`wide` 이상)에서는 옆 탐색의 맨 아래에 이름과 단계가 두 줄로 서고 메뉴가 위로 열린다. 좁은 폭에서는 위 막대 첫 줄
// 오른쪽에 이름만 든 단추가 서고 메뉴가 아래로 열리며, 단계는 메뉴 맨 위에 보인다. 두 벌을 그리지 않고 같은 요소의 배치만
// 바꾼다(AdminFrame 의 머리 주석과 같은 까닭).
//
// 메뉴의 항목은 "비밀번호 바꾸기"(내 비밀번호 화면 `/password` 로 가는 링크. 글은 보드 cmp-account 를 따른다)와 "로그아웃"이다. 로그아웃은 요청을 처리기로 받는다
// (organisms 는 서버 요청을 props 로 받은 처리기로만 일으킨다). 쿠키를 지우는 응답을 받지 못했으면 `failed` 가 참이고, 메뉴를
// 닫지 않은 채 그 자리에 알린다. 성공하면 화면이 로그인 화면으로 옮겨 가므로 이 부품이 따로 할 일이 없다. 요청이 가는 동안
// 로그아웃 항목은 `disabled` 가 아니라 `aria-busy` 와 `aria-disabled` 다(불러오는 중이라 포커스가 남는다).
//
// 키보드는 메뉴 단추 패턴을 따른다(`hooks/usePopupMenu`). 눌러 열면 첫 항목에 포커스가 가고, Esc 는 닫으며 계정 단추로 돌아온다.
import { Icon } from "@rag-engine/ui";
import Link from "next/link";
import { useId } from "react";
import type { Me } from "../../api/session";
import { usePopupMenu } from "../../hooks/usePopupMenu";

/** 단계의 화면 이름. 계약의 값 둘에 하나씩 맞는다. */
const TIER_LABEL = {
  system_admin: "시스템 관리자",
  admin: "관리자",
} as const satisfies Record<Me["tier"], string>;

const ITEM =
  "flex h-control items-center gap-2 rounded-s px-3 text-left text-body hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

interface AccountMenuProps {
  readonly name: string;
  readonly tier: Me["tier"];
  /** 로그아웃 요청이 가는 동안 참이다. 이 동안 다시 누를 수 없다. */
  readonly pending: boolean;
  /** 쿠키를 지우는 응답을 받지 못했다. 다시 누르면 걷힌다. */
  readonly failed: boolean;
  readonly onLogOut: () => Promise<void>;
  /**
   * 메뉴를 연 채 그린다. 화면(pages)은 쓰지 않는다. 사진 비교는 누르기 전의 그림이라, 열린 모양을 사진에 남기려는 견본이
   * args 로 그린다.
   */
  readonly initiallyOpen?: boolean;
}

export function AccountMenu({
  name,
  tier,
  pending,
  failed,
  onLogOut,
  initiallyOpen = false,
}: AccountMenuProps) {
  // 요청이 가는 동안에는 닫지 않는다(응답을 못 본 채 사라지지 않게).
  const menu = usePopupMenu({ initiallyOpen, canClose: !pending });
  const menuId = useId();

  return (
    <div
      ref={menu.rootRef}
      className="relative order-2 wide:order-none wide:mt-auto wide:border-t wide:border-border wide:pt-3"
    >
      {menu.open ? (
        // 카드(테두리와 그림자)는 이름 없는 상자다. 메뉴(`role="menu"`)는 메뉴 항목만 자식으로 가질 수 있어서 알림을 그 밖, 같은
        // 카드 안에 나란히 둔다.
        <div className="absolute top-full right-0 z-10 mt-1 flex min-w-cell-max flex-col rounded-m border border-border bg-bg-raised p-1 shadow-float wide:top-auto wide:right-0 wide:bottom-full wide:left-0 wide:mt-0 wide:mb-1">
          <div
            ref={menu.menuRef}
            id={menuId}
            role="menu"
            aria-label={`${name} 계정`}
            className="flex flex-col"
            onKeyDown={menu.onMenuKeyDown}
          >
            {/* 좁은 폭의 단추에는 이름만 있어 단계를 메뉴 맨 위에 보인다. 넓은 폭은 단추에 이미 있다. */}
            <div className="flex flex-col px-3 py-2 wide:hidden">
              <span className="font-mono text-mono font-medium">{name}</span>
              <span className="text-small text-text-muted">{TIER_LABEL[tier]}</span>
            </div>
            <div role="separator" className="my-1 border-t border-border wide:hidden" />
            <Link href="/password" role="menuitem" tabIndex={-1} className={ITEM}>
              <Icon name="lock" size="16" />
              비밀번호 바꾸기
            </Link>
            <button
              type="button"
              role="menuitem"
              tabIndex={-1}
              aria-busy={pending}
              aria-disabled={pending}
              onClick={() => {
                if (!pending) {
                  void onLogOut();
                }
              }}
              className={ITEM}
            >
              <Icon name="log-out" size="16" />
              로그아웃
            </button>
          </div>
          {failed ? (
            <p role="alert" className="px-3 py-2 text-small text-danger">
              로그아웃하지 못했습니다. 다시 누르세요.
            </p>
          ) : null}
        </div>
      ) : null}
      <button
        ref={menu.triggerRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={menu.open}
        aria-controls={menu.open ? menuId : undefined}
        onClick={menu.toggle}
        className={`flex h-control w-full items-center gap-1 rounded-m px-2 text-left text-body hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring wide:h-auto wide:gap-2 wide:px-3 wide:py-2 ${menu.open ? "bg-bg-active" : ""}`}
      >
        {/* 단추의 이름은 글자에서 나온다("계정 메뉴 열기, kim.dev 시스템 관리자"). 보이는 글자가 이름에 든다는 접근성 규칙을 지키려고
            `aria-label` 을 두지 않는다. 좁은 폭에서는 단계를 화면에서만 숨겨 이름에는 남긴다. 글상자 사이의 공백은 배치(CSS)가 아니라
            공백 글자(`{" "}`)로 넣는다. 그래야 CSS 가 없는 jsdom 에서도, 글상자를 블록으로 바꾸는 브라우저에서도 이름이 같다. */}
        <span className="sr-only">계정 메뉴 열기,</span>{" "}
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="truncate font-mono text-mono font-medium">{name}</span>{" "}
          <span className="sr-only text-small text-text-muted wide:not-sr-only wide:block">
            {TIER_LABEL[tier]}
          </span>
        </span>
        <span className="shrink-0 text-text-muted">
          <Icon name="chevrons-up-down" size="16" />
        </span>
      </button>
    </div>
  );
}
