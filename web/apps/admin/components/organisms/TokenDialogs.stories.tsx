// 토큰 화면의 창 견본(보드 fx-tokens-issue, fx-tokens-issued, fx-tokens-revoke). 발급 양식(처음, 채운 admin, 칸마다의 거절, 칸을
// 가리지 못한 실패), 발급한 값 창, 회수 확인(처음, 거절됨)이다. 창은 값을 props 로만 받으므로 견본은 값을 고정해 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import { aKnowledgeBaseId } from "../../testing/ids";
import { anIssued } from "../../testing/tokens";
import { IssuedTokenDialog, IssueTokenDialog, RevokeTokenDialog } from "./TokenDialogs";

const meta = {
  title: "organisms/TokenDialogs",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

const PROBLEM = {
  type: "about:blank",
  title: "문제",
  request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
} as const;

const FIRST = { name: "", role: "reader", knowledgeBases: [], expiryText: "" } as const;

const KNOWLEDGE_BASES = [
  { id: aKnowledgeBaseId("sales"), name: "영업 지원", isDefault: false },
  { id: aKnowledgeBaseId("dev"), name: "개발 문서", isDefault: false },
  { id: aKnowledgeBaseId("default"), name: "전사 지식", isDefault: true },
];

/** 발급 양식. 처음 모습이다. reader 가 골라져 있고 지식베이스는 전부, 만료는 비어 있다. */
export const Issue: Story = {
  render: () => (
    <IssueTokenDialog
      value={{ ...FIRST, name: "claude-desktop-team" }}
      onChange={fn()}
      knowledgeBases={KNOWLEDGE_BASES}
      issues={{}}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog", { name: "토큰 발급" }));
    await expect(dialog.getByRole("radio", { name: /reader/ })).toHaveProperty("checked", true);
    await expect(dialog.getByRole("button", { name: /지식베이스 고르기/ })).toHaveProperty(
      "disabled",
      false,
    );
  },
};

/** reader 에 지식베이스 둘을 골랐다. 고른 지식베이스가 칩으로 서고 칩마다 빼기 단추가 있다. */
export const IssueChosen: Story = {
  render: () => (
    <IssueTokenDialog
      value={{
        ...FIRST,
        name: "support-bot",
        knowledgeBases: [aKnowledgeBaseId("sales"), aKnowledgeBaseId("dev")],
      }}
      onChange={fn()}
      knowledgeBases={KNOWLEDGE_BASES}
      issues={{}}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog", { name: "토큰 발급" }));
    await expect(dialog.getByRole("button", { name: "영업 지원 빼기" })).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "개발 문서 빼기" })).toBeTruthy();
    await expect(dialog.queryByRole("button", { name: "전사 지식 빼기" })).toBeNull();
  },
};

/** admin 을 골랐다. 지식베이스 칸은 꺼지고 만료 시각을 적었다. */
export const IssueAdmin: Story = {
  render: () => (
    <IssueTokenDialog
      value={{
        name: "groupware-push",
        role: "admin",
        knowledgeBases: [],
        expiryText: "2027-05-31 00:00",
      }}
      onChange={fn()}
      knowledgeBases={KNOWLEDGE_BASES}
      issues={{}}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog", { name: "토큰 발급" }));
    await expect(dialog.getByRole("button", { name: /지식베이스 고르기/ })).toHaveProperty(
      "disabled",
      true,
    );
  },
};

/** 이름을 비웠고 만료 시각의 꼴이 틀렸다. 각 칸 아래에 사람의 말이 선다. */
export const IssueInvalid: Story = {
  render: () => (
    <IssueTokenDialog
      value={{ ...FIRST, expiryText: "내일" }}
      onChange={fn()}
      knowledgeBases={KNOWLEDGE_BASES}
      issues={{
        name: "이름을 적으세요.",
        expiresAt: "만료 시각을 2027-05-31 00:00 꼴로 적으세요.",
      }}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("이름을 적으세요.")).toBeTruthy();
    await expect(dialog.getByText("만료 시각을 2027-05-31 00:00 꼴로 적으세요.")).toBeTruthy();
  },
};

/** 칸을 가리지 못한 실패(서버 오류). 창 안에 알림이 서고 양식은 그대로다. */
export const IssueFailed: Story = {
  render: () => (
    <IssueTokenDialog
      value={{ ...FIRST, name: "claude-desktop-team" }}
      onChange={fn()}
      knowledgeBases={KNOWLEDGE_BASES}
      issues={{ rest: "서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요." }}
      pending={false}
      failure={failureOf(500, { ...PROBLEM, status: 500, code: "internal_error" })}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert").textContent).toContain(
      "토큰을 발급하지 못했습니다",
    );
  },
};

/** 발급한 토큰의 값. 한 번만 보인다는 경고와 복사 단추가 선다. */
export const Issued: Story = {
  render: () => (
    <IssuedTokenDialog issued={anIssued({ name: "claude-desktop-team" })} onClose={fn()} />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(
      within(canvasElement).getByRole("dialog", {
        name: "claude-desktop-team 토큰을 발급했습니다",
      }),
    );
    await expect(dialog.getByText("이 값은 지금 한 번만 보입니다")).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "복사" })).toBeTruthy();
  },
};

/** 만료 시각이 있는 admin 토큰의 값. 요약 줄이 만료를 보인다. */
export const IssuedAdmin: Story = {
  render: () => (
    <IssuedTokenDialog
      issued={anIssued({
        name: "groupware-push",
        role: "admin",
        expires_at: new Date(2027, 4, 31, 0, 0).toISOString(),
      })}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("2027-05-31 00:00")).toBeTruthy();
  },
};

/** 회수 확인. */
export const Revoke: Story = {
  render: () => (
    <RevokeTokenDialog
      name="ops-script"
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", {
      name: "ops-script 토큰을 회수합니다",
    });
    await expect(dialog.textContent).toContain("이 토큰으로 오는 요청은 곧바로 거부됩니다.");
  },
};

/** 회수가 거절됐다(그 사이 토큰이 사라졌다). */
export const RevokeRejected: Story = {
  render: () => (
    <RevokeTokenDialog
      name="ops-script"
      pending={false}
      failure={failureOf(404, { ...PROBLEM, status: 404, code: "token_not_found" })}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert").textContent).toContain(
      "토큰을 찾을 수 없습니다.",
    );
  },
};
