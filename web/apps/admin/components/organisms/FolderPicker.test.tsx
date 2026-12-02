// 폴더 고르기(티켓 20, 명세 "폴더 목록"). 폴더 한 줄이 세 갈래(고를 수 있음, 다른 원천이 씀, 아래를 다른 원천이 씀)로 어떻게
// 보이고 무엇이 눌리는지, 1000개가 넘을 때 이름을 직접 적는 칸, 읽는 중과 읽지 못함을 본다. 부품은 요청을 모르므로 서버 없이 그린다.

import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";
import { failureOf } from "../../api/failure";
import { aFolder, aFolderList } from "../../testing/folders";
import type { FolderListState } from "../../hooks/queries/sources/folders";
import { FolderPicker } from "./FolderPicker";

interface Shown {
  readonly path?: string;
  readonly state: FolderListState;
  readonly selected?: string;
  readonly disabled?: boolean;
}

function show({ path = "", state, selected = "", disabled = false }: Shown) {
  const handlers = { onOpen: vi.fn(), onSelect: vi.fn(), onReload: vi.fn() };
  render(
    <FolderPicker
      path={path}
      state={state}
      selected={selected}
      disabled={disabled}
      onOpen={handlers.onOpen}
      onSelect={handlers.onSelect}
      onReload={handlers.onReload}
    />,
  );
  return handlers;
}

const ready = (...folders: ReturnType<typeof aFolder>[]): FolderListState => ({
  status: "ready",
  list: aFolderList("", folders),
});

describe("폴더 한 줄의 세 갈래", () => {
  test("고를 수 있는 폴더는 이름을 누르면 고르고 화살표를 누르면 들어간다", async () => {
    const { onSelect, onOpen } = show({ state: ready(aFolder("manuals")) });

    await userEvent.click(screen.getByRole("button", { name: "manuals" }));
    await userEvent.click(screen.getByRole("button", { name: "manuals 안으로 들어가기" }));

    expect(onSelect).toHaveBeenCalledExactlyOnceWith("manuals");
    expect(onOpen).toHaveBeenCalledExactlyOnceWith("manuals");
  });

  test("다른 원천이 쓰는 폴더는 그 원천의 이름과 함께 고르지도 들어가지도 못한다", () => {
    show({
      state: ready(
        aFolder("handbook", { selectable: false, used_by: "nas-handbook", contains_used: true }),
        aFolder("manuals2", { selectable: false, used_by: "nas-manuals" }),
      ),
    });

    const choose = screen.getByRole("button", { name: /handbook.*nas-handbook이 씁니다/ });
    expect(choose).toHaveProperty("disabled", true);
    expect(screen.getByRole("button", { name: "handbook 안으로 들어가기" })).toHaveProperty(
      "disabled",
      true,
    );
    expect(screen.getByRole("button", { name: /manuals2.*nas-manuals가 씁니다/ })).toBeTruthy();
  });

  test("아래 폴더를 다른 원천이 쓰면 고르지는 못해도 들어갈 수 있다", async () => {
    const { onOpen } = show({
      state: ready(aFolder("contracts", { selectable: false, contains_used: true })),
    });

    expect(
      screen.getByRole("button", { name: /contracts.*아래 폴더를 다른 원천이 씁니다/ }),
    ).toHaveProperty("disabled", true);
    await userEvent.click(screen.getByRole("button", { name: "contracts 안으로 들어가기" }));

    expect(onOpen).toHaveBeenCalledExactlyOnceWith("contracts");
  });

  test("고른 폴더는 눌린 채로 보이고 아래에 이름이 적힌다", () => {
    show({ state: ready(aFolder("manuals"), aFolder("faq")), selected: "manuals" });

    expect(
      screen.getByRole("button", { name: /^manuals\s*골랐음$/ }).getAttribute("aria-pressed"),
    ).toBe("true");
    expect(screen.getByRole("button", { name: "faq" }).getAttribute("aria-pressed")).toBe("false");
    expect(screen.getByText(/고른 폴더/).textContent).toContain("manuals");
  });

  test("아직 고르지 않았으면 고른 폴더가 없다고 적는다", () => {
    show({ state: ready(aFolder("manuals")) });

    expect(screen.getByText("고른 폴더가 없습니다.")).toBeTruthy();
  });

  test("막으면 어느 단추도 누를 수 없다", () => {
    show({ state: ready(aFolder("manuals")), disabled: true });

    expect(screen.getByRole("button", { name: "manuals" })).toHaveProperty("disabled", true);
    expect(screen.getByRole("button", { name: "manuals 안으로 들어가기" })).toHaveProperty(
      "disabled",
      true,
    );
  });
});

describe("지금 보는 폴더까지의 길", () => {
  test("원천 폴더에서 시작해 토막을 누르면 그 폴더로 올라간다", async () => {
    const { onOpen } = show({ path: "a/b", state: ready() });

    const trail = screen.getByRole("navigation", { name: "폴더 위치" });
    await userEvent.click(within(trail).getByRole("button", { name: "a" }));
    await userEvent.click(within(trail).getByRole("button", { name: "원천 폴더" }));

    expect(onOpen.mock.calls).toEqual([["a"], [""]]);
    expect(within(trail).getByText("b").getAttribute("aria-current")).toBe("location");
  });

  test("원천 폴더 자신을 보고 있으면 올라갈 단추가 없다", () => {
    show({ state: ready() });

    const trail = screen.getByRole("navigation", { name: "폴더 위치" });
    expect(within(trail).queryByRole("button")).toBeNull();
  });
});

describe("목록 아래의 안내", () => {
  test("1000개가 넘으면 이름을 직접 적는 칸이 선다", async () => {
    const { onSelect } = show({
      state: { status: "ready", list: aFolderList("", [aFolder("a"), aFolder("b")], true) },
    });

    expect(
      screen.getByText("폴더가 많아 1000개까지만 보입니다. 이름을 직접 적으세요."),
    ).toBeTruthy();
    await userEvent.type(screen.getByRole("textbox", { name: "폴더 이름" }), "c");

    expect(onSelect).toHaveBeenCalledExactlyOnceWith("c");
  });

  test("넘지 않으면 이름을 적는 칸이 없다", () => {
    show({ state: ready(aFolder("a")) });

    expect(screen.queryByRole("textbox", { name: "폴더 이름" })).toBeNull();
  });

  test("폴더가 없으면 없다고 알린다", () => {
    show({ state: ready() });

    expect(screen.getByText("이 폴더 아래에 폴더가 없습니다.")).toBeTruthy();
  });
});

describe("읽는 중과 읽지 못함", () => {
  test("읽는 중에는 진행 표시가 선다", () => {
    show({ state: { status: "loading" } });

    expect(screen.getByRole("progressbar", { name: "폴더를 읽는 중" })).toBeTruthy();
  });

  test("읽지 못하면 까닭과 다시 읽기가 선다", async () => {
    const failure = failureOf(404, {
      type: "about:blank",
      title: "폴더가 없습니다",
      status: 404,
      code: "folder_not_found",
      request_id: "0190f2c1-0000-7000-8000-000000000001",
    });
    const { onReload } = show({ state: { status: "failed", failure } });

    expect(screen.getByText("폴더 목록을 읽지 못했습니다")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "다시 읽기" }));

    expect(onReload).toHaveBeenCalledOnce();
  });
});
