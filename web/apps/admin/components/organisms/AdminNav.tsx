// 관리자 페이지의 탐색 항목(admin 명세 "화면", 보드 cmp-nav). 틀(AdminFrame)의 `nav` 슬롯에 들고, 넓은 폭에서는 옆 탐색, 좁은
// 폭에서는 위 막대에 선다. 차례는 대시보드, 원천, 문서, 검색 시험, 토큰, 계정이다. 지어진 화면만 둔다. 화면을 짓는 티켓이 자기
// 항목을 이 목록에 더한다.
import { NavGlyph, NavItem } from "../molecules/NavItem";

/** 탐색이 가리키는 화면. */
export type Section = "dashboard" | "sources";

const SOURCES_ICON = (
  <NavGlyph>
    <path
      d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"
      vectorEffect="non-scaling-stroke"
    />
  </NavGlyph>
);

const DASHBOARD_ICON = (
  <NavGlyph>
    <rect width="7" height="9" x="3" y="3" rx="1" vectorEffect="non-scaling-stroke" />
    <rect width="7" height="5" x="14" y="3" rx="1" vectorEffect="non-scaling-stroke" />
    <rect width="7" height="9" x="14" y="12" rx="1" vectorEffect="non-scaling-stroke" />
    <rect width="7" height="5" x="3" y="16" rx="1" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

interface AdminNavProps {
  /** 지금 화면이 든 탐색 항목. 어느 항목에도 들지 않는 화면이면 null 이다. */
  readonly current: Section | null;
}

export function AdminNav({ current }: AdminNavProps) {
  return (
    <>
      <NavItem href="/" icon={DASHBOARD_ICON} current={current === "dashboard"}>
        대시보드
      </NavItem>
      <NavItem href="/sources" icon={SOURCES_ICON} current={current === "sources"}>
        원천
      </NavItem>
    </>
  );
}
