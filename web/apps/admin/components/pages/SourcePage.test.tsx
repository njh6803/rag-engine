// 원천 하나의 화면(`/sources/<이름>`, admin 명세 "화면", 티켓 19). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 설정 요약, 진행
// 막대의 네 갈래, 취소하는 중과 취소됨, 확인 창(지금 동기화, 취소, 지우기)의 글과 보낸 요청, 지우거나 복구하는 중의 표시와 막힌
// 단추, 서버의 409 를 사람의 말로 알리는 것, 5초 주기를 본다.

import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import type { SourceChange } from "../../api/sources";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { serveSources } from "../../testing/sourceServer";
import { aPushSource, aRecord, aSource, at } from "../../testing/sources";
import { SourcePage } from "./SourcePage";

const RUNNING = { status: "running", finished_at: null, started_at: at(11, 26, 19, 26) } as const;
const FAILED_ID = "0190f2c1-0000-7000-8000-0000000000a9";

function change(kind: SourceChange["kind"], remaining: number): SourceChange {
  return {
    kind,
    job_id: "0190f2c1-0000-7000-8000-0000000000c1",
    status: "running",
    remaining_documents: remaining,
  };
}

function show(name = "nas-manuals") {
  return renderPage(<SourcePage name={name} />);
}

describe("설정 요약과 기록", () => {
  test("이름과 문장 한 줄, 설정 요약, 기록 표가 선다", async () => {
    signedIn();
    serveSources({
      source: [aSource()],
      records: [
        [
          aRecord(),
          aRecord({
            id: FAILED_ID,
            trigger: "manual",
            status: "failed",
            failure_code: "source_unreadable",
          }),
        ],
      ],
    });

    show();

    expect(await screen.findByRole("heading", { level: 1, name: "nas-manuals" })).toBeTruthy();
    expect(
      screen.getByText("서버가 매일 02:00에 폴더 manuals에서 문서를 읽어 옵니다."),
    ).toBeTruthy();
    const facts = screen.getByText("종류").closest("dl");
    expect(facts?.textContent).toContain("서버 폴더");
    expect(facts?.textContent).toContain("manuals");
    expect(facts?.textContent).toContain("engineering");
    expect(facts?.textContent).toContain("1,104");
    expect(facts?.textContent).toContain("실패 2, 건너뜀 5");
    expect(facts?.textContent).toContain("11-27 02:00");
    const table = await screen.findByRole("table", { name: "동기화 기록" });
    expect(within(table).getAllByRole("row").length).toBeGreaterThan(2);
    expect(within(table).getByText("손으로")).toBeTruthy();
    expect(within(table).getAllByText("3분 10초").length).toBeGreaterThan(0);
  });

  test("실패한 기록 아래에는 까닭을 사람의 말로 적는다", async () => {
    signedIn();
    serveSources({
      source: [aSource()],
      records: [[aRecord({ status: "failed", failure_code: "source_unreadable" })]],
    });

    show();

    expect(await screen.findByText(/원천의 폴더를 읽을 수 없습니다/)).toBeTruthy();
  });

  test("기록이 없으면 아직 동기화한 적이 없다고 알린다", async () => {
    signedIn();
    serveSources({ source: [aSource({ last_sync: null })], records: [[]] });

    show();

    expect(await screen.findByText("아직 동기화한 적이 없습니다.")).toBeTruthy();
  });

  test("밀어 넣는 원천은 동기화 단추도 기록 표도 없다", async () => {
    signedIn();
    serveSources({ source: [aPushSource("groupware-push")], records: [[]] });

    show("groupware-push");

    expect(await screen.findByRole("heading", { level: 1, name: "groupware-push" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "지금 동기화" })).toBeNull();
    expect(screen.queryByRole("table", { name: "동기화 기록" })).toBeNull();
    expect(screen.getByRole("button", { name: "groupware-push의 동작" })).toBeTruthy();
  });

  test("기본으로 있는 원천에는 지우기가 없다", async () => {
    signedIn();
    serveSources({ source: [aPushSource("upload")], records: [[]] });

    show("upload");

    await screen.findByRole("heading", { level: 1, name: "upload" });
    expect(screen.queryByRole("button", { name: "upload의 동작" })).toBeNull();
  });
});

describe("도는 동기화의 진행", () => {
  const withRecord = (record: Parameters<typeof aRecord>[0]) => {
    signedIn();
    serveSources({
      source: [aSource({ last_sync: aRecord({ ...RUNNING, ...record }) })],
      records: [[aRecord({ ...RUNNING, ...record })]],
    });
    show();
  };

  test("목록과 처리한 수가 있으면 처리한 수 나누기 목록이다", async () => {
    withRecord({ listed: 152, processed: 96, added: 2, updated: 5 });

    const bar = await screen.findByRole("progressbar", { name: "파일 96 / 152개를 읽었습니다" });

    expect(bar.getAttribute("aria-valuenow")).toBe("96");
    expect(bar.getAttribute("aria-valuemax")).toBe("152");
    expect(screen.getByText("동기화 중입니다")).toBeTruthy();
    expect(screen.getByText(/지금까지 더함 2, 바꿈 5입니다/)).toBeTruthy();
  });

  test("목록을 받기 전이면 목록을 받는 중이다", async () => {
    withRecord({ listed: null, processed: null });

    const bar = await screen.findByRole("progressbar", { name: "목록을 받는 중" });

    expect(bar.getAttribute("aria-valuenow")).toBeNull();
  });

  test("파일이 0 이면 0 으로 나누지 않고 다 찬 막대다", async () => {
    withRecord({ listed: 0, processed: 0 });

    const bar = await screen.findByRole("progressbar", { name: "읽을 파일이 없습니다" });

    expect(bar.getAttribute("aria-valuenow")).toBe("1");
    expect(bar.getAttribute("aria-valuemax")).toBe("1");
  });

  test("처리한 수가 없는 옛 기록에는 막대를 그리지 않는다", async () => {
    withRecord({ listed: 152, processed: null });

    await screen.findByText("동기화 중입니다");

    expect(screen.queryByRole("progressbar")).toBeNull();
  });

  test("취소 표시가 있고 도는 기록은 취소하는 중이고 취소 단추가 막힌다", async () => {
    withRecord({ cancel_requested_at: at(11, 26, 19, 30), listed: 152, processed: 96 });

    expect(await screen.findByText("취소하는 중입니다")).toBeTruthy();
    expect(screen.getAllByText("취소하는 중").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "동기화 취소" }).hasAttribute("disabled")).toBe(true);
  });

  test("지움 자리는 아직이고 지금 동기화는 막혀 취소가 선다", async () => {
    withRecord({ listed: 152, processed: 96 });

    const table = await screen.findByRole("table", { name: "동기화 기록" });

    expect(within(table).getByText("아직")).toBeTruthy();
    expect(screen.getByRole("button", { name: "지금 동기화" }).hasAttribute("disabled")).toBe(true);
    expect(screen.getByRole("button", { name: "동기화 취소" }).hasAttribute("disabled")).toBe(
      false,
    );
  });

  test("취소한 기록은 취소됨으로 보이고 까닭 줄은 없다", async () => {
    signedIn();
    serveSources({
      source: [
        aSource({ last_sync: aRecord({ status: "failed", failure_code: "sync_cancelled" }) }),
      ],
      records: [[aRecord({ status: "failed", failure_code: "sync_cancelled" })]],
    });

    show();

    const table = await screen.findByRole("table", { name: "동기화 기록" });
    expect(within(table).getByText("취소됨")).toBeTruthy();
    expect(within(table).queryByText("동기화하지 못했습니다.")).toBeNull();
  });
});

describe("지금 동기화", () => {
  test("창이 열리고 옵션을 켜지 않으면 둘 다 거짓으로 보낸다", async () => {
    signedIn();
    const server = serveSources({ source: [aSource()], records: [[aRecord()]] });
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "지금 동기화" }));

    const dialog = await screen.findByRole("dialog", { name: "nas-manuals를 지금 동기화합니다" });
    await user.click(within(dialog).getByRole("button", { name: "동기화 시작" }));

    await expect
      .poll(() => server.calls)
      .toEqual([
        {
          method: "POST",
          path: "/api/v1/admin/sources/nas-manuals/sync",
          body: { reread: false, apply_empty: false },
        },
      ]);
    await expect.poll(() => screen.queryByRole("dialog")).toBeNull();
  });

  test("모두 다시 읽기와 빈 목록도 반영을 켜면 그 값으로 보낸다", async () => {
    signedIn();
    const server = serveSources({ source: [aSource()], records: [[aRecord()]] });
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "지금 동기화" }));
    const dialog = await screen.findByRole("dialog");

    await user.click(within(dialog).getByRole("checkbox", { name: /모두 다시 읽기/ }));
    await user.click(within(dialog).getByRole("checkbox", { name: /빈 목록도 반영/ }));
    await user.click(within(dialog).getByRole("button", { name: "동기화 시작" }));

    await expect
      .poll(() => server.calls.map((call) => call.body))
      .toEqual([{ reread: true, apply_empty: true }]);
  });

  test("그 사이 동기화가 시작됐으면 창에 사람의 말로 알리고 창을 둔다", async () => {
    signedIn();
    serveSources({ source: [aSource()], records: [[aRecord()]] });
    network.use(
      http.post(api("/admin/sources/:name/sync"), () =>
        HttpResponse.json(problem("sync_in_progress", "진행 중", 409), { status: 409 }),
      ),
    );
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "지금 동기화" }));
    const dialog = await screen.findByRole("dialog");

    await user.click(within(dialog).getByRole("button", { name: "동기화 시작" }));

    expect((await within(dialog).findByRole("alert")).textContent).toContain(
      "이 원천의 동기화가 이미 돌고 있습니다.",
    );
  });

  test("취소를 누르면 요청을 보내지 않고 창을 닫는다", async () => {
    signedIn();
    const server = serveSources({ source: [aSource()], records: [[aRecord()]] });
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "지금 동기화" }));

    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "취소" }),
    );

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toEqual([]);
  });
});

describe("동기화 취소", () => {
  const running = aRecord({ ...RUNNING, id: FAILED_ID, listed: 152, processed: 96 });

  async function openCancel() {
    signedIn();
    const server = serveSources({
      source: [aSource({ last_sync: running })],
      records: [[running]],
    });
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "동기화 취소" }));
    return {
      server,
      user,
      dialog: await screen.findByRole("dialog", { name: "동기화를 취소합니다" }),
    };
  }

  test("확인 창은 이미 반영된 문서가 남고 아직 지우지 않은 것은 지우지 않는다고 알린다", async () => {
    const { dialog } = await openCancel();

    expect(dialog.textContent).toContain("이미 반영된 문서는 그대로 남습니다");
    expect(dialog.textContent).toContain(
      "원천에서 사라진 문서 가운데 아직 지우지 않은 것은 지우지 않습니다",
    );
    expect(within(dialog).getByRole("button", { name: "계속하기" })).toBeTruthy();
  });

  test("동기화 취소를 누르면 그 기록의 취소를 보낸다", async () => {
    const { server, user, dialog } = await openCancel();

    await user.click(within(dialog).getByRole("button", { name: "동기화 취소" }));

    await expect
      .poll(() => server.calls)
      .toEqual([
        {
          method: "POST",
          path: `/api/v1/admin/sources/nas-manuals/sync-records/${FAILED_ID}/cancel`,
          body: null,
        },
      ]);
    await expect.poll(() => screen.queryByRole("dialog")).toBeNull();
  });

  test("계속하기는 요청 없이 창을 닫는다", async () => {
    const { server, user, dialog } = await openCancel();

    await user.click(within(dialog).getByRole("button", { name: "계속하기" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toEqual([]);
  });

  test("그 사이 끝난 동기화(409)면 창을 닫고 다시 읽은 결과와 함께 사람의 말로 알린다", async () => {
    const finished = aRecord({ id: FAILED_ID, status: "succeeded" });
    signedIn();
    const server = serveSources({
      source: [aSource({ last_sync: running }), aSource({ last_sync: finished })],
      records: [[running], [finished]],
    });
    network.use(
      http.post(api("/admin/sources/:name/sync-records/:id/cancel"), () =>
        HttpResponse.json(problem("sync_not_running", "돌고 있지 않음", 409), { status: 409 }),
      ),
    );
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "동기화 취소" }));
    const dialog = await screen.findByRole("dialog", { name: "동기화를 취소합니다" });

    await user.click(within(dialog).getByRole("button", { name: "동기화 취소" }));

    expect(await screen.findByText("이미 끝난 동기화입니다")).toBeTruthy();
    expect(screen.getByText(/취소하지 않았습니다. 그 사이에 동기화가 끝났고/)).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    await expect.poll(() => screen.queryByText("동기화 중입니다")).toBeNull();
    expect(screen.getByRole("button", { name: "지금 동기화" }).hasAttribute("disabled")).toBe(
      false,
    );
    expect(server.reads()).toBeGreaterThan(2);
  });
});

describe("일시 중지와 다시 시작", () => {
  test("일시 중지를 누르면 보내고, 중지된 원천은 알림과 다시 시작을 보인다", async () => {
    signedIn();
    const server = serveSources({
      source: [aSource(), aSource({ paused: true, next_run_at: null })],
      records: [[aRecord()]],
    });
    const user = userEvent.setup();
    show();

    await user.click(await screen.findByRole("button", { name: "일시 중지" }));

    await expect
      .poll(() => server.calls)
      .toEqual([{ method: "POST", path: "/api/v1/admin/sources/nas-manuals/pause", body: null }]);
    expect(await screen.findByText("일시 중지된 원천입니다")).toBeTruthy();
    expect(screen.getByRole("button", { name: "다시 시작" })).toBeTruthy();
  });

  test("다시 시작을 누르면 보낸다", async () => {
    signedIn();
    const server = serveSources({
      source: [aSource({ paused: true, next_run_at: null })],
      records: [[aRecord()]],
    });
    const user = userEvent.setup();
    show();

    await user.click(await screen.findByRole("button", { name: "다시 시작" }));

    await expect
      .poll(() => server.calls)
      .toEqual([{ method: "POST", path: "/api/v1/admin/sources/nas-manuals/resume", body: null }]);
  });
});

describe("원천 지우기와 복구", () => {
  async function openDelete() {
    signedIn();
    const server = serveSources({ source: [aSource()], records: [[aRecord()]] });
    const user = userEvent.setup();
    show();
    await user.click(await screen.findByRole("button", { name: "nas-manuals의 동작" }));
    await user.click(await screen.findByRole("menuitem", { name: "지우기" }));
    return {
      server,
      user,
      dialog: await screen.findByRole("dialog", { name: "nas-manuals를 지웁니다" }),
    };
  }

  test("지우기 창은 문서 수와 폴더를 건드리지 않는다는 말을 보이고 지우기를 보낸다", async () => {
    const { server, user, dialog } = await openDelete();
    expect(dialog.textContent).toContain("이 원천의 문서 1,104건이 곧바로 검색에서 빠지고");
    expect(dialog.textContent).toContain("서버 폴더의 파일은 건드리지 않습니다");

    await user.click(within(dialog).getByRole("button", { name: "지우기" }));

    await expect
      .poll(() => server.calls)
      .toEqual([{ method: "DELETE", path: "/api/v1/admin/sources/nas-manuals", body: null }]);
  });

  test("앞선 지우기나 복구가 안 끝났으면(409) 창에 사람의 말로 알린다", async () => {
    const { user, dialog } = await openDelete();
    network.use(
      http.delete(api("/admin/sources/:name"), () =>
        HttpResponse.json(problem("source_change_in_progress", "진행 중", 409), { status: 409 }),
      ),
    );

    await user.click(within(dialog).getByRole("button", { name: "지우기" }));

    expect((await within(dialog).findByRole("alert")).textContent).toContain(
      "앞선 지우기, 복구, 그룹 옮기기가 아직 끝나지 않았습니다. 잠시 뒤에 다시 하세요.",
    );
  });

  test("지운 원천은 알림과 복구 단추를 보이고 복구를 보낸다", async () => {
    signedIn();
    const server = serveSources({
      source: [aSource({ deleted_at: at(11, 12, 9, 0) })],
      records: [[aRecord()]],
    });
    const user = userEvent.setup();
    show();
    expect(await screen.findByText("지운 원천입니다")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "지금 동기화" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "복구" }));

    await expect
      .poll(() => server.calls)
      .toEqual([{ method: "POST", path: "/api/v1/admin/sources/nas-manuals/restore", body: null }]);
  });
});

// 서버의 실제 모양이다. 지우기를 요청하면 그 자리에서 지운 표시(`deleted_at`)가 붙고 문서는 작업자가 뒤에서 옮긴다. 복구를
// 요청하면 지운 표시가 그 자리에서 걷히고 문서를 되살리는 일이 뒤에서 이어진다.
describe("지우는 중과 복구하는 중", () => {
  test("지우는 중이면 남은 문서 수를 보이고 복구 단추가 막힌다", async () => {
    signedIn();
    serveSources({
      source: [aSource({ deleted_at: at(11, 26, 9, 0), change: change("delete", 412) })],
      records: [[aRecord()]],
    });

    show();

    expect(
      await screen.findByRole("progressbar", { name: "nas-manuals: 지우는 중, 남은 문서 412건" }),
    ).toBeTruthy();
    expect(screen.getAllByText("지우는 중").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "복구" }).hasAttribute("disabled")).toBe(true);
    expect(screen.queryByRole("button", { name: "지금 동기화" })).toBeNull();
  });

  test("복구하는 중이면 남은 문서 수를 보이고 지우기만 막히며 동기화와 일시 중지는 누를 수 있다", async () => {
    signedIn();
    serveSources({
      source: [aSource({ change: change("restore", 87) })],
      records: [[aRecord()]],
    });
    const user = userEvent.setup();

    show();

    expect(
      await screen.findByRole("progressbar", { name: "nas-manuals: 복구하는 중, 남은 문서 87건" }),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "지금 동기화" }).hasAttribute("disabled")).toBe(
      false,
    );
    expect(screen.getByRole("button", { name: "일시 중지" }).hasAttribute("disabled")).toBe(false);
    await user.click(screen.getByRole("button", { name: "nas-manuals의 동작" }));
    expect(
      (await screen.findByRole("menuitem", { name: "지우기" })).getAttribute("aria-disabled"),
    ).toBe("true");
  });

  test("복구를 눌렀을 때 앞선 지우기가 안 끝났으면(409) 화면 위에 사람의 말로 알린다", async () => {
    signedIn();
    serveSources({ source: [aSource({ deleted_at: at(11, 12, 9, 0) })], records: [[aRecord()]] });
    network.use(
      http.post(api("/admin/sources/:name/restore"), () =>
        HttpResponse.json(problem("source_change_in_progress", "진행 중", 409), { status: 409 }),
      ),
    );
    const user = userEvent.setup();
    show();

    await user.click(await screen.findByRole("button", { name: "복구" }));

    expect(
      (await screen.findByText("동작하지 못했습니다")).closest("[role]")?.textContent,
    ).toContain("앞선 지우기, 복구, 그룹 옮기기가 아직 끝나지 않았습니다. 잠시 뒤에 다시 하세요.");
  });
});

describe("읽는 중과 읽지 못함", () => {
  test("원천을 처음 읽는 동안에는 읽는 중을 보인다", async () => {
    signedIn();
    serveSources({ source: [aSource()], records: [[aRecord()]] });

    show();

    expect(await screen.findByRole("progressbar", { name: "원천을 읽는 중" })).toBeTruthy();
    await screen.findByRole("heading", { level: 1, name: "nas-manuals" });
    expect(screen.queryByRole("progressbar", { name: "원천을 읽는 중" })).toBeNull();
  });

  test("기록 읽기만 실패해도 알린다", async () => {
    signedIn();
    serveSources({ source: [aSource()], records: [[aRecord()]] });
    network.use(
      http.get(api("/admin/sources/:name/sync-records"), () =>
        HttpResponse.json(problem("internal_error", "서버에 문제가 생겼습니다.", 500), {
          status: 500,
        }),
      ),
    );

    show();

    expect((await screen.findByRole("status")).textContent).toContain("값을 새로 읽지 못했습니다");
    expect(screen.getByRole("heading", { level: 1, name: "nas-manuals" })).toBeTruthy();
  });
});

describe("읽지 못할 때", () => {
  test("없는 원천이면 사람의 말로 알리고 본문은 없다", async () => {
    signedIn();
    serveSources({ source: [], records: [[]] });

    show("none");

    const alert = await screen.findByRole("status");
    expect(alert.textContent).toContain("원천을 찾을 수 없습니다.");
    expect(screen.queryByRole("heading", { level: 1 })).toBeNull();
  });
});

describe("다시 읽는 주기", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  async function elapse(ms: number): Promise<void> {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  }

  test("도는 동기화가 있으면 원천과 기록을 5초마다 읽는다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    signedIn();
    const record = aRecord({ ...RUNNING, listed: 10, processed: 4 });
    const server = serveSources({ source: [aSource({ last_sync: record })], records: [[record]] });
    show();
    await elapse(100);
    const first = server.reads();

    await elapse(5_000);

    expect(server.reads()).toBeGreaterThan(first);
  });

  test("지우는 작업이 있으면 5초마다 읽는다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    signedIn();
    const server = serveSources({
      source: [aSource({ change: change("delete", 3) })],
      records: [[aRecord()]],
    });
    show();
    await elapse(100);
    const first = server.reads();

    await elapse(5_000);

    expect(server.reads()).toBeGreaterThan(first);
  });

  test("취소 창을 열어 둔 사이 새 동기화가 시작돼도 창을 열 때 본 동기화를 취소한다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    const first = aRecord({ ...RUNNING, id: FAILED_ID });
    const second = aRecord({ ...RUNNING, id: "0190f2c1-0000-7000-8000-0000000000b2" });
    signedIn();
    const server = serveSources({
      source: [aSource({ last_sync: first }), aSource({ last_sync: second })],
      records: [[first], [second, first]],
    });
    show();
    await elapse(100);
    act(() => {
      screen.getByRole("button", { name: "동기화 취소" }).click();
    });
    await elapse(100);
    const dialog = screen.getByRole("dialog", { name: "동기화를 취소합니다" });
    const before = server.reads();
    // 창이 열린 채 5초 주기 읽기가 새 동기화를 읽어 온다.
    await elapse(5_000);
    expect(server.reads()).toBeGreaterThan(before);

    act(() => {
      within(dialog).getByRole("button", { name: "동기화 취소" }).click();
    });
    await elapse(100);

    expect(server.calls).toEqual([
      {
        method: "POST",
        path: `/api/v1/admin/sources/nas-manuals/sync-records/${FAILED_ID}/cancel`,
        body: null,
      },
    ]);
  });

  test("도는 것이 없으면 5초가 지나도 읽지 않는다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    signedIn();
    const server = serveSources({ source: [aSource()], records: [[aRecord()]] });
    show();
    await elapse(100);
    const first = server.reads();

    await elapse(5_000);

    expect(server.reads()).toBe(first);
  });
});

describe("그룹 옮기기", () => {
  test("옮기는 동안 남은 문서 수를 알리고 지우기만 막는다", async () => {
    signedIn();
    serveSources({ source: [aSource({ change: change("move_group", 412) })], records: [[]] });

    renderPage(<SourcePage name="nas-manuals" />);

    expect(
      await screen.findByText(
        "nas-manuals: 문서를 engineering 그룹으로 옮기는 중입니다. 남은 문서 412건",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "지금 동기화" })).toHaveProperty("disabled", false);
    await userEvent.setup().click(screen.getByRole("button", { name: "nas-manuals의 동작" }));
    expect(
      (await screen.findByRole("menuitem", { name: "지우기" })).getAttribute("aria-disabled"),
    ).toBe("true");
  });
});
