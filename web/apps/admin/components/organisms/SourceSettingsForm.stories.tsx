// 원천 설정 양식 견본(보드 src-settings). 서버가 가진 값으로 채운 처음 모양, 고친 모양, 저장한 모양, 폴더를 고르는 모양, 서버가
// 거절한 모양, 연결 확인의 결과, 요청이 가는 동안이다. 폴더 고르기는 요청을 아는 쪽이 만들어 넘기므로 견본 목록을 그대로 넘긴다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { settingsOf } from "../../format/sourceSettings";
import { aFolder, aFolderList } from "../../testing/folders";
import { aGroup, inKnowledgeBases } from "../../testing/groups";
import { aGroupId } from "../../testing/ids";
import { aSource } from "../../testing/sources";
import { FolderPicker } from "./FolderPicker";
import { SourceSettingsForm } from "./SourceSettingsForm";

const SOURCE = aSource({
  config: { folder: "manuals" },
  exclude_patterns: ["**/~$*", "*.tmp"],
  schedule: "0 2 * * *",
});

const GROUPS = [
  aGroup("전사 공통", { is_default: true, knowledge_bases: inKnowledgeBases("전사 지식") }),
  aGroup("engineering", { knowledge_bases: inKnowledgeBases("개발 문서") }),
  aGroup("platform", { knowledge_bases: inKnowledgeBases("개발 문서", "전사 지식") }),
  aGroup("신규 사업"),
];

const picker = (
  <FolderPicker
    path=""
    state={{
      status: "ready",
      list: aFolderList("", [
        aFolder("manuals"),
        aFolder("faq"),
        aFolder("handbook", { selectable: false, used_by: "nas-handbook" }),
      ]),
    }}
    selected="manuals"
    disabled={false}
    onOpen={fn()}
    onSelect={fn()}
    onReload={fn()}
  />
);

const meta = {
  title: "organisms/SourceSettingsForm",
  component: SourceSettingsForm,
  parameters: { layout: "padded" },
  args: {
    source: SOURCE,
    value: settingsOf(SOURCE),
    groups: GROUPS,
    onChange: fn(),
    issues: {},
    pending: false,
    changed: false,
    saved: false,
    picker,
    check: { pending: false, outcome: null },
    onCheck: fn(),
    onSubmit: fn(),
    onReset: fn(),
  },
} satisfies Meta<typeof SourceSettingsForm>;

export default meta;
type Story = StoryObj<typeof meta>;

const CHECKED_AT = new Date(2026, 10, 26, 19, 38, 30);

/** 서버가 가진 값 그대로. 고치지 않아 저장과 되돌리기가 막혀 있다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("button", { name: "저장" })).toHaveProperty("disabled", true);
    await expect(canvas.getByRole("combobox", { name: "그룹" })).toHaveProperty(
      "value",
      aGroupId("engineering"),
    );
    await expect(canvas.getByRole("radio", { name: "매일" })).toHaveProperty("checked", true);
  },
};

/** 일정과 제외 패턴을 고쳤다. 저장과 되돌리기를 누를 수 있다. */
export const Changed: Story = {
  args: {
    value: {
      folder: "manuals",
      excludeText: "**/~$*\n*.tmp\n*.bak",
      schedule: { ...settingsOf(SOURCE).schedule, kind: "weekly" },
      groupId: aGroupId("engineering"),
    },
    changed: true,
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("button", { name: "저장" })).toHaveProperty(
      "disabled",
      false,
    );
  },
};

/** 방금 저장했다. */
export const Saved: Story = { args: { saved: true } };

/** 폴더 고르기를 열었다. */
export const PickingFolder: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole("button", { name: "폴더 고르기" }));
    await expect(canvas.getByRole("group", { name: "폴더 고르기" })).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "폴더 고르기 닫기" })).toBeTruthy();
  },
};

/** 서버가 폴더를 거절했다. */
export const FolderRejected: Story = {
  args: {
    issues: { folder: "다른 원천이 쓰는 폴더와 겹칩니다. 다른 폴더를 고르세요." },
    changed: true,
  },
};

/** 서버가 직접 쓴 일정을 거절했다. */
export const ScheduleRejected: Story = {
  args: {
    source: aSource({ schedule: "99 * * * *" }),
    value: settingsOf(aSource({ schedule: "99 * * * *" })),
    issues: {
      schedule: "일정 표현식이 맞지 않습니다. 분, 시, 일, 월, 요일 다섯 칸을 띄어 쓰세요.",
    },
    changed: true,
  },
};

/** 연결 확인: 읽었다. */
export const CheckPassed: Story = {
  args: { check: { pending: false, outcome: { ok: true, at: CHECKED_AT } } },
};

/** 연결 확인: 서버가 폴더를 읽지 못했다. */
export const CheckFailed: Story = {
  args: {
    check: {
      pending: false,
      outcome: { ok: false, at: CHECKED_AT, message: "원천의 폴더를 읽을 수 없습니다." },
    },
  },
};

/** 저장하는 요청이 가는 동안 모든 칸이 막힌다. */
export const Pending: Story = {
  args: { pending: true, changed: true },
};

/** 그룹을 바꿨다(보드 src-settings). 저장하면 문서를 옮긴다는 글이 칸 아래에 선다. */
export const GroupChanged: Story = {
  args: { value: { ...settingsOf(SOURCE), groupId: aGroupId("platform") }, changed: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/저장하면 이 원천의 문서 1,104건을 platform 그룹으로/u),
    ).toBeTruthy();
  },
};

/** 어느 지식베이스에도 들지 않은 그룹을 골랐다. 검색되지 않는다는 경고가 선다. */
export const GroupWithoutKnowledgeBase: Story = {
  args: { value: { ...settingsOf(SOURCE), groupId: aGroupId("신규 사업") }, changed: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/이 원천의 문서가 검색되지 않습니다/u),
    ).toBeTruthy();
    // 새로 만들 조각이 없어 수집 중이라고 말하지 않는다.
    await expect(within(canvasElement).getByText(/파일은 다시 읽지 않습니다/u)).toBeTruthy();
  },
};
