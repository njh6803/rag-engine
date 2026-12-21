// 상태 배지(admin 명세 "화면", 보드 cmp-badge). 문서, 작업, 동기화의 상태를 아이콘 모양과 말로 함께 보인다. 색만으로 상태를
// 가르지 않는다. 바탕을 칠하지 않고 `border` 테두리 안에 상태색의 글자와 아이콘을 둔다. 치수는 부품 패키지의 `StatusBadge`
// (높이 22px, 안쪽 왼쪽 6px, 오른쪽 8px, 14px 아이콘과 글자 사이 4px, 모서리 4px, 글자 `badge`)와 같다. 그 부품은 실행의 상태
// 넷만 알아서, 관리자 화면의 상태 열두 가지를 이 앱의 부품 하나로 둔다. 보드에 있는 상태는 모두 여기 든다. 이 티켓의 화면은
// 문서의 일곱(대기, 수집 중, 성공, 지식베이스 없음, 건너뜀, 실패, 임시 삭제)을 쓰고 나머지는 원천과 동기화 화면이 쓴다.
//
// 부품 패키지의 `Icon` 에 없는 모양(시계, 새로 고침, 휴지통)은 이 파일이, 점선 원은 `DashedCircleIcon` 이 같은 선(1.5px, 둥근 끝)으로 그린다. 부품 패키지는
// 복사본이라 고치지 않는다(`COPIED_FROM.md`).
import { Icon } from "@rag-engine/ui";
import type { ReactNode } from "react";
import { DashedCircleIcon } from "./DashedCircleIcon";

export type BadgeState =
  | "pending"
  | "running"
  | "syncing"
  | "indexed"
  | "no_knowledge_base"
  | "done"
  | "active"
  | "skipped"
  | "failed"
  | "canceled"
  | "paused"
  | "deleted";

export const BADGE_STATES = [
  "pending",
  "running",
  "syncing",
  "indexed",
  "no_knowledge_base",
  "done",
  "active",
  "skipped",
  "failed",
  "canceled",
  "paused",
  "deleted",
] as const satisfies readonly BadgeState[];

type Glyph = "check" | "x" | "minus" | "pause" | "clock" | "refresh" | "trash" | "dashed";

const ROWS: Readonly<
  Record<BadgeState, { text: string; glyph: Glyph; tone: string; dashed?: true }>
> = {
  pending: { text: "대기", glyph: "clock", tone: "text-text-muted" },
  running: { text: "수집 중", glyph: "refresh", tone: "text-info" },
  syncing: { text: "동기화 중", glyph: "refresh", tone: "text-info" },
  indexed: { text: "성공", glyph: "check", tone: "text-success" },
  // 검색에 나오지 않는 문서(group-kb 티켓 12). 테두리를 점선으로 그어 성공과 색만이 아닌 모양으로 가른다.
  no_knowledge_base: {
    text: "지식베이스 없음",
    glyph: "dashed",
    tone: "text-text-muted",
    dashed: true,
  },
  done: { text: "성공", glyph: "check", tone: "text-success" },
  active: { text: "활성", glyph: "check", tone: "text-success" },
  skipped: { text: "건너뜀", glyph: "minus", tone: "text-text-muted" },
  failed: { text: "실패", glyph: "x", tone: "text-danger" },
  canceled: { text: "취소됨", glyph: "minus", tone: "text-text-muted" },
  paused: { text: "일시 중지", glyph: "pause", tone: "text-warning" },
  deleted: { text: "임시 삭제", glyph: "trash", tone: "text-text-muted" },
};

const BASE =
  "inline-flex h-badge w-fit shrink-0 items-center gap-1 whitespace-nowrap rounded-s border border-border bg-transparent pr-2 pl-badge-start text-badge";

function Drawn({ children }: { readonly children: ReactNode }) {
  return (
    <svg
      width="14"
      height="14"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="shrink-0"
    >
      {children}
    </svg>
  );
}

function GlyphOf({ glyph }: { readonly glyph: Glyph }) {
  switch (glyph) {
    case "check":
      return <Icon name="circle-check" size="14" />;
    case "x":
      return <Icon name="circle-x" size="14" />;
    case "minus":
      return <Icon name="circle-minus" size="14" />;
    case "pause":
      return <Icon name="circle-pause" size="14" />;
    case "clock":
      return (
        <Drawn>
          <circle cx="12" cy="12" r="10" vectorEffect="non-scaling-stroke" />
          <polyline points="12 6 12 12 16 14" vectorEffect="non-scaling-stroke" />
        </Drawn>
      );
    case "refresh":
      return (
        <Drawn>
          <path
            d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"
            vectorEffect="non-scaling-stroke"
          />
          <path d="M21 3v5h-5" vectorEffect="non-scaling-stroke" />
          <path
            d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"
            vectorEffect="non-scaling-stroke"
          />
          <path d="M8 16H3v5" vectorEffect="non-scaling-stroke" />
        </Drawn>
      );
    case "dashed":
      return <DashedCircleIcon size={14} />;
    case "trash":
      return (
        <Drawn>
          <path d="M3 6h18" vectorEffect="non-scaling-stroke" />
          <path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6" vectorEffect="non-scaling-stroke" />
          <path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2" vectorEffect="non-scaling-stroke" />
        </Drawn>
      );
  }
}

interface StateBadgeProps {
  readonly state: BadgeState;
}

export function StateBadge({ state }: StateBadgeProps) {
  const { text, glyph, tone, dashed } = ROWS[state];
  return (
    <span className={`${BASE} ${tone}${dashed === undefined ? "" : " border-dashed"}`}>
      <GlyphOf glyph={glyph} />
      {text}
    </span>
  );
}
