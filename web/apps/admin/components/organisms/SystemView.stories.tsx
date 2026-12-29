// 시스템 화면 본문의 견본(보드 sys-b, Main, sys-empty, sys-m, sys-creating, sys-timeout, sys-cmd). 틀(AdminFrame) 안에서 그린다. 문제가 있는
// 묶음(기본), 확인 못 함이 든 묶음, 모두 정상, 가장 최근 묶음을 읽지 못함, 묶음 없음(처음), 묶음 폴더 없음, 줄 끝 메뉴를 연 화면, 읽는
// 중, 읽지 못한 화면, 그리고 묶음을 만드는 중, 시간 초과, 이미 생성하는 중, 파일을 쓰지 못함, 명령으로 생성하는 절을 편 화면이다.
// 좁은 폭(보드는 375, 사진은 320)은 사진 비교가 같은 견본을 두 폭으로 찍어 따로 두지 않는다. 시각 글자는 서버가 알려 준 시간대(Asia/Seoul)로
// 쓰므로 어느 곳에서 열어도 같다. 누르면 일어나는 일(생성, 삭제)은 화면 시험(`pages/SystemPage.test`)이 본다. 만드는 중과 실패한
// 모양은 사진이 클릭하기 전의 그림이라 `preview` 로 미리 준다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import {
  aBundle,
  aBundleList,
  aCommandBundle,
  aCreated,
  aLatest,
  aRelease,
  databaseDownChecks,
  problemChecks,
} from "../../testing/diagnostics";
import { expectEveryRowMenuShown } from "../../testing/rowMenus";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { SystemView } from "./SystemView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

/** 보드 sys-m 의 네 묶음. 최근 것부터다. */
const FOUR = [
  aBundle(),
  aCommandBundle(),
  aBundle({
    name: "rag-engine-diag-20261210-0005.json",
    created_at: "2026-12-10T00:05:00Z",
    size_bytes: 94 * 1024,
  }),
  aBundle({
    name: "rag-engine-diag-20261202-0530.json",
    created_at: "2026-12-02T05:30:00Z",
    size_bytes: 91 * 1024,
  }),
];

const meta = {
  title: "organisms/SystemView",
  component: SystemView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame
        nav={<AdminNav current="system" showAccounts showBackups showSystem />}
        account={account}
      >
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    list: aBundleList(FOUR, { latest: aLatest(problemChecks()) }),
    folderMissing: false,
    reading: false,
    release: aRelease(),
    releaseReading: false,
    actions: { create: fn(() => Promise.resolve(aCreated())), remove: fn(async () => {}) },
    onRefresh: fn(),
  },
} satisfies Meta<typeof SystemView>;

export default meta;
type Story = StoryObj<typeof meta>;

/**
 * 기본 화면(보드 sys-b). 머리 설명 끝에 시간대가 붙고, 점검 결과 상자는 문제 두 줄과 정상인 점검의 문장을 보인다. 목록은 묶음마다
 * 생성 시각, 생성 방법, 크기, 파일이고 줄 끝에 내려받기와 메뉴가 선다.
 */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { level: 1, name: "시스템" })).toBeVisible();
    await expect(canvas.getByText(/시각은 Asia\/Seoul입니다\.$/)).toBeVisible();
    await expect(canvas.getByRole("button", { name: "새로 고침" })).toBeVisible();
    await expect(canvas.getByText("4개")).toBeVisible();
    await expect(canvas.getByText("문제 2")).toBeVisible();
    await expect(canvas.getByRole("list", { name: "문제가 있는 점검" })).toBeVisible();
    const table = canvas.getByRole("table", { name: "진단 묶음, 최근 것부터" });
    // 좁은 폭에서는 열 머리가 화면에서 숨어(`hidden wide:table-header-group`) 접근성 트리에서 빠지므로 `hidden: true` 로 찾는다.
    await expect(
      within(table)
        .getAllByRole("columnheader", { hidden: true })
        .map((head) => head.textContent),
    ).toEqual(["생성 시각", "생성 방법", "크기", "파일", "동작"]);
    await expect(canvas.getByRole("heading", { level: 2, name: "릴리스" })).toBeVisible();
    await expect(canvas.getByText("릴리스 번호")).toBeVisible();
  },
};

/** 문제 하나에 확인 못 함 셋(보드 표본 b에서 원천 폴더도 명세대로 확인 못 함으로 바꿨다). 문제가 있으면 표지는 문제 개수이고, 확인 못 함인 줄은 흐린 빼기 표시와 글이 붙는다. */
export const WithUnchecked: Story = {
  args: { list: aBundleList(FOUR, { latest: aLatest(databaseDownChecks()) }) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("문제 1")).toBeVisible();
    await expect(canvas.getAllByText("확인 못 함")).toHaveLength(3);
  },
};

/** 모두 정상(보드 Main). 머리와 줄 없이 한 문장만 서고, 쓰지 않는 점검이 문장 끝에 붙는다. */
export const AllNormal: Story = {
  args: { list: aBundleList(FOUR) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText(/점검이 모두 정상입니다\./)).toBeVisible();
    await expect(canvas.queryByRole("list", { name: "문제가 있는 점검" })).toBeNull();
  },
};

/** 가장 최근 묶음의 점검 결과를 읽지 못했다. 안내 한 줄이 서고 목록과 내려받기는 그대로다. */
export const LatestUnreadable: Story = {
  args: { list: aBundleList(FOUR, { latest: aLatest(null) }) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText(
        "가장 최근 묶음의 점검 결과를 읽지 못했습니다. 파일을 내려받아 직접 여세요.",
      ),
    ).toBeVisible();
    await expect(canvas.getAllByRole("link", { name: /진단 묶음 내려받기$/ })).toHaveLength(4);
  },
};

/** 묶음이 없는 처음의 설치(보드 sys-empty). 빈 상태가 서고 점검 결과 상자와 표는 없다. */
export const Empty: Story = {
  args: { list: aBundleList([]) },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("아직 진단 묶음이 없습니다")).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
    await expect(canvas.getByRole("heading", { level: 2, name: "릴리스" })).toBeVisible();
  },
};

/** 묶음 폴더가 없는 설치. 묶음 절에 경고 하나가 서고 릴리스 절은 그대로 보인다. */
export const FolderMissing: Story = {
  args: { list: null, folderMissing: true },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("진단 묶음을 둘 폴더가 없습니다")).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
    await expect(canvas.getByText("릴리스 번호")).toBeVisible();
  },
};

/**
 * 줄 끝 메뉴를 연 채. 메뉴의 항목은 "삭제" 하나다. 화면이 창보다 길면 전체를 찍는 사진이 창 높이를 바꾸고, 창 크기가 바뀌면 메뉴가
 * 닫힌다. 그래서 넓은 폭의 창에 다 들어오게 묶음과 계약을 하나씩만 둔다.
 */
export const MenuOpen: Story = {
  args: {
    list: aBundleList([aBundle()]),
    release: aRelease({ contracts: [{ name: "검색 도구", version: "1" }] }),
    preview: { openMenuOf: "rag-engine-diag-20261213-0120.json" },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("menuitem", { name: "삭제" })).toBeVisible();
  },
};

/** 줄마다 메뉴를 연다. 어느 줄에서나 항목이 모두 보이고 표는 밀리지 않는다. */
export const EveryRowMenu: Story = {
  tags: ["judgment"],
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "진단 묶음 표", 4);
  },
};

/** 묶음이 하나뿐인 표에서 메뉴를 연다. 표가 메뉴보다 낮아도 잘리지 않는다. */
export const SingleRowMenu: Story = {
  tags: ["judgment"],
  args: { list: aBundleList([aBundle()]) },
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "진단 묶음 표", 1);
  },
};

/** 묶음을 만드는 중(보드 sys-creating). "진단 묶음 생성"이 꺼지고 글자 자리에 도는 표시가 서며, 그 아래에 "점검하는 중입니다"가 선다. */
export const Creating: Story = {
  args: { preview: { creating: true } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("점검하는 중입니다. 30초까지 걸릴 수 있습니다.")).toBeVisible();
    await expect(canvas.getByRole("button", { name: "진단 묶음 생성" })).toBeDisabled();
  },
};

/** 30초 안에 답을 받지 못했다(보드 sys-timeout). 머리 아래에 경고 알림이 서고 끝의 링크가 명령 절을 편다. */
export const TimedOut: Story = {
  args: { preview: { createFailure: new RequestFailure(500, null) } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("30초 안에 답을 받지 못했습니다")).toBeVisible();
    await expect(canvas.getByRole("link", { name: "명령으로 생성하는 법" })).toBeVisible();
    await expect(canvas.getByRole("button", { name: "진단 묶음 생성" })).toBeEnabled();
  },
};

/** 앞선 생성이 아직 돈다(스토리 22). 정보 알림이 같은 자리에 선다. */
export const AlreadyCreating: Story = {
  args: {
    preview: {
      createFailure: new RequestFailure(409, {
        type: "about:blank",
        title: "이미 생성하는 중입니다",
        status: 409,
        code: "diagnostic_bundle_in_progress",
        request_id: "0190f2c1-0000-7000-8000-000000000001",
      }),
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText("이미 진단 묶음을 생성하는 중입니다. 잠시 뒤 '새로 고침'을 누르세요."),
    ).toBeVisible();
  },
};

/** 점검은 끝났으나 파일을 쓰지 못했다. 위험 알림이 같은 자리에 선다. */
export const WriteFailed: Story = {
  args: {
    preview: {
      createFailure: new RequestFailure(503, {
        type: "about:blank",
        title: "진단 묶음 파일을 쓰지 못했습니다",
        status: 503,
        code: "diagnostic_bundle_write_failed",
        request_id: "0190f2c1-0000-7000-8000-000000000001",
      }),
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByText(
        "진단 묶음 파일을 쓰지 못했습니다. 서버의 디스크에 남은 자리가 있는지 보세요.",
      ),
    ).toBeVisible();
  },
};

/** "명령으로 생성" 절을 편 화면(보드 sys-cmd). 네 단계가 글, 명령, "명령 복사"와 함께 서고 넷째 단계 아래에 로그의 주의가 붙는다. */
export const CommandOpen: Story = {
  args: { preview: { commandOpen: true } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getAllByRole("button", { name: "명령 복사" })).toHaveLength(5);
    await expect(
      canvas.getByText(
        "로그에는 문서의 파일 경로와 접속 주소가 실릴 수 있습니다. 보내기 전에 훑어보세요.",
      ),
    ).toBeVisible();
  },
};

/** 처음 읽는 중. 묶음 절과 릴리스 절에 읽는 중 표시만 선다. */
export const Reading: Story = {
  args: { list: null, reading: true, release: null, releaseReading: true },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { level: 1, name: "시스템" })).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
  },
};

/** 한 번도 읽지 못한 채 실패했다. 머리 아래에 알림이 서고 두 절의 내용은 비어 있다. */
export const ReadFailed: Story = {
  args: {
    list: null,
    reading: false,
    release: null,
    releaseReading: false,
    notice: (
      <ReadFailureAlert
        since={new Date("2026-12-13T01:20:00Z")}
        readAt={null}
        error={new RequestFailure(null, null)}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("값을 새로 읽지 못했습니다")).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
  },
};
