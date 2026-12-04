// 원본 탭 안의 견본(보드 doc-original과 doc-original-states). 확인 중, PDF 뷰어, 화면에서 볼 수 없는 형식, 바뀜(409), 읽지 못함(503),
// 그 밖의 실패다. 뷰어 칸은 정적 견본에 뷰어 파일이 없어 빈 문서(`about:blank`)를 연다. 실제 뷰어는 e2e 가 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import type { components } from "@rag-engine/api-client";
import { RequestFailure } from "../../api/failure";
import { OriginalPanel } from "./OriginalPanel";

const ADDRESS = "/api/v1/admin/documents/0190f2c1-0000-7000-8000-000000000101/original";

function problemFailure(
  status: number,
  code: components["schemas"]["ErrorCode"],
  title: string,
): RequestFailure {
  return new RequestFailure(status, {
    type: "about:blank",
    title,
    status,
    code,
    request_id: "0190f2c1-0000-7000-8000-000000000001",
  });
}

const meta = {
  title: "organisms/OriginalPanel",
  component: OriginalPanel,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <div className="flex flex-col p-4">
        <div className="overflow-hidden rounded-l border border-border bg-bg-raised">
          <Story />
        </div>
      </div>
    ),
  ],
  args: {
    probe: { state: "ready" },
    pdf: true,
    viewerSrc: "about:blank",
    downloadHref: ADDRESS,
    fileName: "장비 점검 매뉴얼 v4.pdf",
    folder: "manuals",
  },
} satisfies Meta<typeof OriginalPanel>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 불러 보는 중. 뷰어는 아직 열지 않는다. */
export const Checking: Story = {
  args: { probe: { state: "checking" } },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("원본을 확인하는 중입니다.")).toBeTruthy();
    await expect(canvasElement.querySelector("iframe")).toBeNull();
  },
};

/** PDF. 뷰어 칸 아래에 내려받기가 선다. */
export const Pdf: Story = {
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByTitle("원본 PDF")).toBeTruthy();
    await expect(screen.getByRole("link", { name: "원본 내려받기" }).getAttribute("href")).toBe(
      ADDRESS,
    );
  },
};

/** 화면에서 볼 수 없는 형식(DOCX, HWPX). 말과 내려받기만 있다. */
export const NotViewable: Story = {
  args: { pdf: false, fileName: "2026 출장 규정.docx" },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText(/이 형식은 화면에서 볼 수 없습니다/u)).toBeTruthy();
    await expect(screen.getByRole("link", { name: "원본 내려받기" })).toBeTruthy();
    await expect(canvasElement.querySelector("iframe")).toBeNull();
  },
};

/** 원천의 파일이 마지막 동기화 뒤에 바뀌었거나 사라졌다(409 `original_changed`). */
export const Changed: Story = {
  args: {
    probe: { state: "failed", error: problemFailure(409, "original_changed", "원본이 바뀜") },
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(
        "원천의 파일이 마지막 동기화 뒤에 바뀌었거나 사라졌습니다. 다음 동기화가 반영합니다.",
      ),
    ).toBeTruthy();
  },
};

/** 원천의 폴더를 읽지 못했다(503 `source_unreadable`). 보드 doc-original-states 의 경고다. */
export const Unreadable: Story = {
  args: {
    probe: { state: "failed", error: problemFailure(503, "source_unreadable", "원천을 읽지 못함") },
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("원본을 읽지 못했습니다")).toBeTruthy();
    await expect(screen.getByText("manuals")).toBeTruthy();
  },
};

/** 폴더 이름을 모를 때(지운 원천이거나 원천 목록을 읽지 못했을 때)도 같은 경고를 이름 없이 보인다. */
export const UnreadableWithoutFolder: Story = {
  args: {
    folder: null,
    probe: { state: "failed", error: problemFailure(503, "source_unreadable", "원천을 읽지 못함") },
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/서버에서 원천의 폴더가 보이지 않아/u),
    ).toBeTruthy();
  },
};

/** 서버에 닿지 못했다. 실패 알림이다. */
export const Unreachable: Story = {
  args: { probe: { state: "failed", error: new Error("network") } },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요."),
    ).toBeTruthy();
  },
};
