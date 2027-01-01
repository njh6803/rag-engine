// 관리자 페이지의 탐색 항목(admin 명세 "화면", 보드 cmp-nav). 틀(AdminFrame)의 `nav` 슬롯에 들고, 넓은 폭에서는 옆 탐색, 좁은
// 폭에서는 위 막대에 선다. 차례는 대시보드, 원천, 문서, 그룹, 지식베이스, 검색 시험, 검색 평가, 토큰, 백업, 계정, 시스템이다. 지어진 화면만 둔다. 화면을 짓는
// 티켓이 자기 항목을 이 목록에 더한다. 백업, 계정, 시스템은 시스템 관리자에게만 보인다.
import { NavGlyph, NavItem } from "../molecules/NavItem";

/** 탐색이 가리키는 화면. */
export type Section =
  | "dashboard"
  | "sources"
  | "documents"
  | "groups"
  | "knowledgeBases"
  | "search"
  | "evaluations"
  | "tokens"
  | "backups"
  | "accounts"
  | "system";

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

// 문서 줄의 아이콘은 보드 cmp-nav 의 파일 모양(lucide `file-text`)이다.
const DOCUMENTS_ICON = (
  <NavGlyph>
    <path
      d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"
      vectorEffect="non-scaling-stroke"
    />
    <path d="M14 2v4a2 2 0 0 0 2 2h4" vectorEffect="non-scaling-stroke" />
    <path d="M10 9H8" vectorEffect="non-scaling-stroke" />
    <path d="M16 13H8" vectorEffect="non-scaling-stroke" />
    <path d="M16 17H8" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

// 그룹 줄의 아이콘은 보드 cmp-nav 의 겹친 판 모양이다(lucide `layers`). 부품 패키지에 없어 같은 선(1.5px)으로 직접 그린다.
const GROUPS_ICON = (
  <NavGlyph>
    <path
      d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"
      vectorEffect="non-scaling-stroke"
    />
    <path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65" vectorEffect="non-scaling-stroke" />
    <path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

// 지식베이스 줄의 아이콘은 보드 cmp-nav 의 책꽂이 모양이다(lucide `library`). 부품 패키지에 없어 같은 선(1.5px)으로 직접 그린다.
const KNOWLEDGE_BASES_ICON = (
  <NavGlyph>
    <path d="m16 6 4 14" vectorEffect="non-scaling-stroke" />
    <path d="M12 6v14" vectorEffect="non-scaling-stroke" />
    <path d="M8 8v12" vectorEffect="non-scaling-stroke" />
    <path d="M4 4v16" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

// 검색 시험 줄의 아이콘은 돋보기다(lucide `search`).
const SEARCH_ICON = (
  <NavGlyph>
    <circle cx="11" cy="11" r="8" vectorEffect="non-scaling-stroke" />
    <path d="m21 21-4.3-4.3" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

// 검색 평가 줄의 아이콘은 보드 cmp-nav 의 과녁 모양(lucide `target`)이다. 부품 패키지에 없어 같은 선(1.5px)으로 직접 그린다.
const EVALUATIONS_ICON = (
  <NavGlyph>
    <circle cx="12" cy="12" r="10" vectorEffect="non-scaling-stroke" />
    <circle cx="12" cy="12" r="6" vectorEffect="non-scaling-stroke" />
    <circle cx="12" cy="12" r="2" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

// 토큰 줄의 아이콘은 보드 cmp-nav 의 열쇠 모양(lucide `key-round`)이다.
const TOKENS_ICON = (
  <NavGlyph>
    <path
      d="M2.586 17.414A2 2 0 0 0 2 18.828V21a1 1 0 0 0 1 1h3a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h1a1 1 0 0 0 1-1v-1a1 1 0 0 1 1-1h.172a2 2 0 0 0 1.414-.586l.814-.814a6.5 6.5 0 1 0-4-4z"
      vectorEffect="non-scaling-stroke"
    />
    <circle cx="16.5" cy="7.5" r=".5" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

// 백업 줄의 아이콘은 보드 cmp-nav 의 데이터베이스 백업 모양(lucide `database-backup`)이다. 부품 패키지에 없어 같은 선(1.5px)으로
// 직접 그린다.
const BACKUPS_ICON = (
  <NavGlyph>
    <ellipse cx="12" cy="5" rx="9" ry="3" vectorEffect="non-scaling-stroke" />
    <path d="M3 12a9 3 0 0 0 5 2.69" vectorEffect="non-scaling-stroke" />
    <path d="M21 9.3V5" vectorEffect="non-scaling-stroke" />
    <path d="M3 5v14a9 3 0 0 0 6.47 2.88" vectorEffect="non-scaling-stroke" />
    <path d="M12 12v4h4" vectorEffect="non-scaling-stroke" />
    <path
      d="M13 20a5 5 0 0 0 9-3 4.5 4.5 0 0 0-4.5-4.5c-1.33 0-2.54.54-3.41 1.41L12 16"
      vectorEffect="non-scaling-stroke"
    />
  </NavGlyph>
);

// 계정 줄의 아이콘은 보드 cmp-nav 의 사람 모양(lucide `users`)이다.
const ACCOUNTS_ICON = (
  <NavGlyph>
    <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" vectorEffect="non-scaling-stroke" />
    <circle cx="9" cy="7" r="4" vectorEffect="non-scaling-stroke" />
    <path d="M22 21v-2a4 4 0 0 0-3-3.87" vectorEffect="non-scaling-stroke" />
    <path d="M16 3.13a4 4 0 0 1 0 7.75" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

// 시스템 줄의 아이콘은 보드 cmp-nav 의 서버 모양이다(lucide `server`). 부품 패키지에 없어 같은 선(1.5px)으로 직접 그린다.
const SYSTEM_ICON = (
  <NavGlyph>
    <rect width="20" height="8" x="2" y="2" rx="2" ry="2" vectorEffect="non-scaling-stroke" />
    <rect width="20" height="8" x="2" y="14" rx="2" ry="2" vectorEffect="non-scaling-stroke" />
    <line x1="6" x2="6.01" y1="6" y2="6" vectorEffect="non-scaling-stroke" />
    <line x1="6" x2="6.01" y1="18" y2="18" vectorEffect="non-scaling-stroke" />
  </NavGlyph>
);

interface AdminNavProps {
  /** 지금 화면이 든 탐색 항목. 어느 항목에도 들지 않는 화면이면 null 이다. */
  readonly current: Section | null;
  /** 계정 줄을 보이는가. 계정을 다룰 수 있는 시스템 관리자에게만 참이다(관리자의 탐색에는 이 줄이 없다). */
  readonly showAccounts?: boolean;
  /** 시스템 줄을 보이는가. 진단 묶음을 다룰 수 있는 시스템 관리자에게만 참이다(계정 줄 다음, 맨 끝이다). */
  readonly showSystem?: boolean;
  /** 백업 줄을 보이는가. 백업을 다룰 수 있는 시스템 관리자에게만 참이다. */
  readonly showBackups?: boolean;
  /** 백업 줄에 경고 세모를 붙이는가. 백업 경고가 하나라도 있을 때 참이다. */
  readonly backupWarning?: boolean;
  /** "검색 평가" 줄에 경고 세모를 붙이는가. 일정으로 돈 평가가 떨어졌거나 실패했을 때 참이다. */
  readonly evaluationWarning?: boolean;
}

export function AdminNav({
  current,
  showAccounts = false,
  showSystem = false,
  showBackups = false,
  backupWarning = false,
  evaluationWarning = false,
}: AdminNavProps) {
  return (
    <>
      <NavItem href="/" icon={DASHBOARD_ICON} current={current === "dashboard"}>
        대시보드
      </NavItem>
      <NavItem href="/sources" icon={SOURCES_ICON} current={current === "sources"}>
        원천
      </NavItem>
      <NavItem href="/documents" icon={DOCUMENTS_ICON} current={current === "documents"}>
        문서
      </NavItem>
      <NavItem href="/groups" icon={GROUPS_ICON} current={current === "groups"}>
        그룹
      </NavItem>
      <NavItem
        href="/knowledge-bases"
        icon={KNOWLEDGE_BASES_ICON}
        current={current === "knowledgeBases"}
      >
        지식베이스
      </NavItem>
      <NavItem href="/search" icon={SEARCH_ICON} current={current === "search"}>
        검색 시험
      </NavItem>
      <NavItem
        href="/evaluations"
        icon={EVALUATIONS_ICON}
        current={current === "evaluations"}
        warning={evaluationWarning}
      >
        검색 평가
      </NavItem>
      <NavItem href="/tokens" icon={TOKENS_ICON} current={current === "tokens"}>
        토큰
      </NavItem>
      {showBackups ? (
        <NavItem
          href="/backups"
          icon={BACKUPS_ICON}
          current={current === "backups"}
          warning={backupWarning}
        >
          백업
        </NavItem>
      ) : null}
      {showAccounts ? (
        <NavItem href="/accounts" icon={ACCOUNTS_ICON} current={current === "accounts"}>
          계정
        </NavItem>
      ) : null}
      {showSystem ? (
        <NavItem href="/system" icon={SYSTEM_ICON} current={current === "system"}>
          시스템
        </NavItem>
      ) : null}
    </>
  );
}
