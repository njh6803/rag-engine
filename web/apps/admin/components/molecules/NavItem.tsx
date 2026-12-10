// 탐색 항목(admin 명세 "화면", 그려 둔 보드 cmp-nav 와 cmp-topbar). 넓은 폭(`wide` 이상)에서는 아이콘 16과 글자, 높이
// `nav-item` 이고, 좁은 폭에서는 위 막대의 글자만, 조작 높이다. 지금 화면의 항목은 `aria-current="page"` 와 반투명 칠
// (`bg-selected`)이다. 아이콘은 글자와 함께 놓인 꾸밈이라 화면 읽기 프로그램에서 숨긴다.
import { Icon } from "@rag-engine/ui";
import Link from "next/link";
import type { ReactNode } from "react";

const STATE = {
  current: "bg-bg-selected font-medium text-text",
  other: "text-text-muted hover:bg-bg-hover hover:text-text",
} as const satisfies Record<"current" | "other", string>;

interface NavItemProps {
  readonly href: string;
  /** 아이콘 그림(16px). 부품 패키지에 없는 그림이면 `NavGlyph` 로 그린다. */
  readonly icon: ReactNode;
  readonly children: string;
  /** 지금 보는 화면의 항목인가. */
  readonly current: boolean;
  /**
   * 확인할 것이 있다. 글자 옆에 경고 세모가 붙고 화면 읽기 이름은 "<글자>, 확인 필요" 가 된다(백업 항목의 경고, 보드 cmp-nav와
   * cmp-topbar).
   */
  readonly warning?: boolean;
}

export function NavItem({ href, icon, children, current, warning = false }: NavItemProps) {
  return (
    <Link
      href={href}
      aria-current={current ? "page" : undefined}
      aria-label={warning ? `${children}, 확인 필요` : undefined}
      className={`flex h-control items-center gap-2 rounded-m px-2 text-body focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring wide:h-nav-item wide:px-3 ${STATE[current ? "current" : "other"]}`}
    >
      <span className="hidden wide:flex">{icon}</span>
      {warning ? (
        <span className="inline-flex items-center gap-1">
          {children}
          <span className="inline-flex text-warning">
            <Icon name="triangle-alert" size="14" />
          </span>
        </span>
      ) : (
        children
      )}
    </Link>
  );
}

/**
 * 부품 패키지의 아이콘에 없는 탐색 그림을 그린다. 그려 둔 보드의 그림(Lucide 의 모양)을 같은 선(화면의 1.5px)으로 그린다.
 * 부품 패키지는 복사본이라 아이콘을 더하려고 고치지 않는다.
 */
export function NavGlyph({ children }: { readonly children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="size-icon-s shrink-0"
    >
      {children}
    </svg>
  );
}
