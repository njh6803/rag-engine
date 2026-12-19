// 지식베이스 생성 창의 견본(보드 kb-create, 화면 19). 처음 모습, 그룹을 고른 모습(목록을 연 채), 리랭커 서버가 없는 설치(스위치가
// 꺼진 채 눌리지 않고 안내가 선다), 칸마다의 거절(이름이 겹침, 청킹과 최소 점수가 규칙에 어긋남), 최소 점수가 리랭커 없이 쓰였다는
// 거절(스위치 아래의 문장과 최소 점수 칸의 위험 테두리), 칸을 가리지 못한 실패, 요청 중이다. 창은 값을 props 로만 받으므로 견본은
// 값을 고정해 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import {
  initialForm,
  MAX_TOKENS_RULE,
  MIN_SCORE_NEEDS_RERANKER,
  MIN_SCORE_RULE,
  NAME_TAKEN,
  OVERLAP_RULE,
} from "../../format/knowledgeBases";
import { aGroup } from "../../testing/groups";
import { aGroupId } from "../../testing/ids";
import { anInstallation, anInstallationWithoutReranker } from "../../testing/knowledgeBases";
import { KnowledgeBaseCreateDialog } from "./KnowledgeBaseCreateDialog";

const PROBLEM = {
  type: "about:blank",
  title: "문제",
  request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
} as const;

const GROUPS = [
  aGroup("기본", { is_default: true, document_count: 1284 }),
  aGroup("설비 매뉴얼", { document_count: 312 }),
  aGroup("인사 규정", { document_count: 48 }),
];

const INSTALLATION = anInstallation();

const meta = {
  title: "organisms/KnowledgeBaseCreateDialog",
  component: KnowledgeBaseCreateDialog,
  parameters: { layout: "fullscreen" },
  args: {
    installation: INSTALLATION,
    groups: GROUPS,
    value: initialForm(INSTALLATION),
    onChange: fn(),
    issues: {},
    pending: false,
    failure: null,
    onSubmit: fn(),
    onClose: fn(),
  },
} satisfies Meta<typeof KnowledgeBaseCreateDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 처음 모습. 청킹은 설치가 정한 처음 값이고 리랭커 스위치는 켜져 있으며 최소 점수 칸은 비어 있다. */
export const Create: Story = {
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog", { name: "지식베이스 생성" }));
    await expect(dialog.getByRole("button", { name: "생성" })).toBeTruthy();
    await expect(dialog.getByRole("switch", { name: "리랭커 사용" })).toBeTruthy();
  },
};

/** 이름과 설명을 적고 그룹 둘을 골랐다. 그룹 목록을 연 채 찍는다. */
export const CreateFilled: Story = {
  args: {
    groupsInitiallyOpen: true,
    value: {
      ...initialForm(INSTALLATION),
      name: "설비 지식베이스",
      description: "설비 매뉴얼과 점검 기록",
      groups: [aGroupId("기본"), aGroupId("설비 매뉴얼")],
      minScore: "0.30",
    },
  },
  play: async ({ canvasElement }) => {
    // 목록을 연 채라 같은 이름이 고른 칩과 목록 항목에 함께 선다. 칩의 빼기 단추는 이름이 하나뿐이다.
    await expect(
      within(canvasElement).getByRole("button", { name: "설비 매뉴얼 빼기" }),
    ).toBeTruthy();
  },
};

/** 리랭커 서버가 없는 설치. 스위치는 꺼진 채 눌리지 않고 그 아래에 안내가 선다. */
export const CreateWithoutReranker: Story = {
  args: {
    installation: anInstallationWithoutReranker(),
    value: initialForm(anInstallationWithoutReranker()),
  },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByRole("switch", { name: "리랭커 사용" }).hasAttribute("disabled")).toBe(
      true,
    );
    await expect(dialog.getByText("설치에 리랭커 서버가 없습니다.")).toBeTruthy();
  },
};

/** 이름이 겹친다는 거절. 이름 칸 아래에 선다. */
export const CreateNameTaken: Story = {
  args: {
    value: { ...initialForm(INSTALLATION), name: "설비 지식베이스" },
    issues: { name: NAME_TAKEN },
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(NAME_TAKEN)).toBeTruthy();
  },
};

/** 청킹과 최소 점수가 모두 규칙에 어긋났다. 칸마다 규칙 문장이 선다. */
export const CreateInvalid: Story = {
  args: {
    value: {
      ...initialForm(INSTALLATION),
      name: "설비 지식베이스",
      maxTokens: "10",
      overlapTokens: "900",
      minScore: "2",
    },
    issues: {
      maxTokens: MAX_TOKENS_RULE,
      overlapTokens: OVERLAP_RULE,
      minScore: MIN_SCORE_RULE,
    },
  },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText(MAX_TOKENS_RULE)).toBeTruthy();
    await expect(dialog.getByText(OVERLAP_RULE)).toBeTruthy();
    await expect(dialog.getByText(MIN_SCORE_RULE)).toBeTruthy();
  },
};

/** 리랭커를 끈 채 최소 점수를 적었다는 거절. 문장은 스위치 아래에 서고 최소 점수 칸에 위험 테두리가 선다. */
export const CreateMinScoreNeedsReranker: Story = {
  args: {
    value: {
      ...initialForm(INSTALLATION),
      name: "설비 지식베이스",
      rerankerEnabled: false,
      minScore: "0.30",
    },
    issues: { reranker: MIN_SCORE_NEEDS_RERANKER },
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(MIN_SCORE_NEEDS_RERANKER)).toBeTruthy();
  },
};

/** 칸을 가리지 못한 실패. 창 위쪽의 위험 알림으로 선다. */
export const CreateFailed: Story = {
  args: {
    value: { ...initialForm(INSTALLATION), name: "설비 지식베이스" },
    issues: { rest: "서버에 문제가 생겼습니다. 잠시 뒤 다시 하세요." },
    failure: failureOf(500, { ...PROBLEM, status: 500, code: "internal_error" }),
  },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(within(alert).getByText("지식베이스를 생성하지 못했습니다")).toBeTruthy();
  },
};

/** 요청이 가는 중. 칸이 잠기고 생성 단추가 도는 표시를 보이며 창은 닫히지 않는다. */
export const CreatePending: Story = {
  args: {
    value: { ...initialForm(INSTALLATION), name: "설비 지식베이스" },
    pending: true,
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "취소" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};
