// 원천과 동기화 기록, 토큰, 백업, 점검 결과, 평가 실행의 상태 배지(admin 명세 "화면", 그려 둔 보드 cmp-badge). 바탕을 칠하지 않고 `border` 테두리 안에 아이콘과
// 글자를 함께 둔다. 색만으로 상태를 가르지 않는다. 부품 패키지의 `StatusBadge` 는 실행의 상태 넷에만 쓰므로 고치지 않고, 같은
// 모양의 배지를 이 앱이 따로 그린다.
//
// 아이콘은 부품 패키지에 있는 것(성공, 실패, 빼기, 일시 중지)과 없는 것(시계, 새로 고침, 휴지통)이 있다. 없는 그림은 보드의 그림
// (Lucide 의 모양)을 같은 선으로 직접 그린다. 아이콘은 글자 옆의 꾸밈이라 화면 읽기 프로그램에서 숨는다.
import { Icon } from "@rag-engine/ui";
import type { ReactNode } from "react";

/** 배지가 보이는 상태. */
export type BadgeState =
  | "queued"
  | "syncing"
  | "cancelling"
  | "succeeded"
  | "failed"
  | "cancelled"
  | "paused"
  | "deleted"
  | "deleting"
  | "restoring"
  | "not_started"
  | "expired"
  | "backing_up"
  // 평가 실행의 상태(eval-screen 티켓 13, 보드 cmp-badge 의 `eval-*`). 실패와 취소됨은 `failed`, `cancelled` 를 쓴다.
  | "eval_waiting"
  | "evaluating"
  | "eval_done"
  | "eval_not_started"
  // LLM 판정의 상태(eval-screen 티켓 24, 보드 cmp-badge 의 `judg*`). 대기, 멈춤, 취소됨은 그림이 없어 명세의 배지다.
  | "judge_waiting"
  | "judging"
  | "judged"
  | "judge_failed"
  | "judge_skipped"
  | "judge_stopped"
  | "judge_cancelled"
  // 진단 묶음의 점검 결과(시스템 화면, 보드 cmp-badge 의 `ok`, `problem`, `unchecked`).
  | "ok"
  | "problem"
  | "unchecked";

interface Look {
  readonly text: string;
  readonly color: string;
  readonly icon: ReactNode;
  /** 테두리를 점선으로 그어 색만이 아닌 모양으로 가른다. */
  readonly dashed?: true;
}

const GLYPH_PROPS = {
  width: 14,
  height: 14,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.5,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
  className: "shrink-0",
} as const;

const CLOCK = (
  <svg {...GLYPH_PROPS}>
    <circle cx="12" cy="12" r="10" vectorEffect="non-scaling-stroke" />
    <polyline points="12 6 12 12 16 14" vectorEffect="non-scaling-stroke" />
  </svg>
);

const REFRESH = (
  <svg {...GLYPH_PROPS}>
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
  </svg>
);

const TRASH = (
  <svg {...GLYPH_PROPS}>
    <path d="M3 6h18" vectorEffect="non-scaling-stroke" />
    <path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6" vectorEffect="non-scaling-stroke" />
    <path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2" vectorEffect="non-scaling-stroke" />
  </svg>
);

const LOOKS = {
  queued: { text: "대기", color: "text-text-muted", icon: CLOCK },
  syncing: { text: "동기화 중", color: "text-info", icon: REFRESH },
  cancelling: { text: "취소하는 중", color: "text-info", icon: REFRESH },
  succeeded: { text: "성공", color: "text-success", icon: <Icon name="circle-check" size="14" /> },
  failed: { text: "실패", color: "text-danger", icon: <Icon name="circle-x" size="14" /> },
  cancelled: {
    text: "취소됨",
    color: "text-text-muted",
    icon: <Icon name="circle-minus" size="14" />,
  },
  paused: {
    text: "일시 중지",
    color: "text-warning",
    icon: <Icon name="circle-pause" size="14" />,
  },
  deleted: { text: "임시 삭제", color: "text-text-muted", icon: TRASH },
  deleting: { text: "지우는 중", color: "text-info", icon: REFRESH },
  restoring: { text: "복구하는 중", color: "text-info", icon: REFRESH },
  not_started: {
    text: "건너뜀",
    color: "text-text-muted",
    icon: <Icon name="circle-minus" size="14" />,
  },
  // 토큰 화면의 만료된 토큰(티켓 12). 보드 cmp-badge 에는 없고 명세 "토큰"이 화면에 더하라고 했다.
  expired: { text: "만료됨", color: "text-warning", icon: CLOCK },
  // 백업 화면에서 만드는 중인 백업(티켓 13). 보드 cmp-badge 의 `backing-up` 이다.
  backing_up: { text: "백업 중", color: "text-info", icon: REFRESH },
  eval_waiting: { text: "대기 중", color: "text-text-muted", icon: CLOCK },
  evaluating: { text: "평가 중", color: "text-info", icon: REFRESH },
  eval_done: { text: "끝남", color: "text-success", icon: <Icon name="circle-check" size="14" /> },
  eval_not_started: {
    text: "시작하지 않음",
    color: "text-text-muted",
    icon: <Icon name="circle-minus" size="14" />,
    dashed: true,
  },
  judge_waiting: { text: "판정 대기", color: "text-text-muted", icon: CLOCK },
  judging: { text: "판정 중", color: "text-info", icon: REFRESH },
  judged: {
    text: "판정 끝남",
    color: "text-success",
    icon: <Icon name="circle-check" size="14" />,
  },
  judge_failed: {
    text: "판정 실패",
    color: "text-danger",
    icon: <Icon name="circle-x" size="14" />,
  },
  judge_skipped: {
    text: "판정 건너뜀",
    color: "text-text-muted",
    icon: <Icon name="circle-minus" size="14" />,
  },
  judge_stopped: {
    text: "판정 멈춤",
    color: "text-warning",
    icon: <Icon name="circle-pause" size="14" />,
  },
  judge_cancelled: {
    text: "판정 취소됨",
    color: "text-text-muted",
    icon: <Icon name="circle-minus" size="14" />,
  },
  ok: { text: "정상", color: "text-success", icon: <Icon name="circle-check" size="14" /> },
  problem: { text: "문제", color: "text-danger", icon: <Icon name="circle-x" size="14" /> },
  unchecked: {
    text: "확인 못 함",
    color: "text-text-muted",
    icon: <Icon name="circle-minus" size="14" />,
  },
} as const satisfies Record<BadgeState, Look>;

interface StateBadgeProps {
  readonly state: BadgeState;
  /** 상태의 글 대신 보일 글. 점검 결과의 표지가 개수를 붙일 때("문제 2") 쓴다. */
  readonly label?: string;
}

export function StateBadge({ state, label }: StateBadgeProps) {
  const look: Look = LOOKS[state];
  return (
    <span
      className={`inline-flex h-badge w-fit shrink-0 items-center gap-1 whitespace-nowrap rounded-s border border-border bg-transparent pr-2 pl-badge-start text-badge ${look.color}${look.dashed === undefined ? "" : " border-dashed"}`}
    >
      {look.icon}
      {label ?? look.text}
    </span>
  );
}
