// 백업 화면(`/backups`, backup-upgrade 명세 "화면", 티켓 13). 시스템 관리자만 열고, 이 화면은 스스로 다시 읽지 않으며, '지금 백업'과
// 삭제는 응답 뒤에 목록을 다시 읽는다. 복원은 이 화면에서 하지 않고 명령만 보인다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import {
  aBackup,
  aBackupList,
  aFailedBackup,
  aManualBackup,
  aMixedBackups,
  aRunningBackup,
} from "../../testing/backups";
import {
  type BackupServer,
  refusingBackupInProgress,
  type Served,
  serveBackups,
} from "../../testing/backupServer";
import { aBackupStatus, aBackupWarning } from "../../testing/dashboard";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { BackupsPage } from "./BackupsPage";

const GB = 1024 ** 3;

/**
 * 시스템 관리자로 로그인하고 백업 서버를 세운다. 로그인이 틀의 백업 상태 응답을 먼저 정하므로, 이 서버의 응답이 그 뒤에 와서
 * 이긴다(뒤에 정한 처리기가 먼저 답한다).
 */
function serving(served?: Served): BackupServer {
  signedIn({ name: "ops-lead" });
  return serveBackups(served);
}

/** 백업 화면을 열고 목록이 서기를 기다린다. 로그인과 서버는 미리 `serving` 으로 정해 둔다. */
async function open() {
  renderPage(<BackupsPage />);
  await screen.findByRole("heading", { level: 1, name: "백업" });
  return screen.findByRole("table", { name: "백업 목록, 최근 것부터" });
}

/** 줄의 글자(생성 시각이 든 줄). */
function rowWith(table: HTMLElement, text: string): HTMLElement {
  const row = within(table)
    .getAllByRole("row")
    .find((candidate) => candidate.textContent.includes(text));
  if (row === undefined) {
    throw new Error(`줄이 없습니다: ${text}`);
  }
  return row;
}

describe("누가 여는가", () => {
  test("시스템 관리자의 탐색에는 백업이 있고 지금 화면으로 표시된다", async () => {
    serving();
    await open();

    const link = screen.getByRole("link", { name: "백업" });
    expect(link.getAttribute("href")).toBe("/backups");
    expect(link.getAttribute("aria-current")).toBe("page");
  });

  test("관리자가 주소로 열면 안내만 보이고 백업 경로를 부르지 않는다", async () => {
    const server = serving();
    signedIn({ tier: "admin", name: "kim.dev" });

    renderPage(<BackupsPage />);

    expect(await screen.findByRole("heading", { level: 1, name: "백업" })).toBeTruthy();
    expect(screen.getByText("이 계정으로는 볼 수 없습니다")).toBeTruthy();
    expect(
      screen.getByText(
        "백업은 시스템 관리자만 다룹니다. 백업이 필요하면 시스템 관리자에게 알리세요.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("link", { name: "백업" })).toBeNull();
    expect(screen.queryByRole("button", { name: "지금 백업" })).toBeNull();
    expect(server.reads()).toEqual({ list: 0, status: 0, schedules: 0 });
  });
});

describe("머리와 목록", () => {
  test("설명 끝에 시간대가 붙고 요약과 개수가 보인다", async () => {
    serving({ list: aBackupList([aManualBackup(), aBackup()], { total_bytes: 44.2 * GB }) });
    await open();

    expect(screen.getByText(/시각은 Asia\/Seoul입니다\.$/)).toBeTruthy();
    expect(screen.getByText("2개")).toBeTruthy();
    expect(
      screen.getByText(
        "모두 2개, 44.2 GB. 백업 볼륨이 든 디스크에 남은 자리 112 GB. 최근 것부터 보입니다.",
      ),
    ).toBeTruthy();
  });

  test("줄마다 생성 시각, 생성 방법, 크기, 상태, 파일이 보인다", async () => {
    serving({ list: aBackupList(aMixedBackups()) });
    const table = await open();

    const manual = rowWith(table, "12-07 12:30");
    expect(manual.textContent).toContain("지금 백업");
    expect(manual.textContent).toContain("2.20 GB");
    expect(manual.textContent).toContain("성공");
    expect(manual.textContent).toContain("rag-engine-20261207T033000Z-now.backup");

    const scheduled = rowWith(table, "12-07 02:00");
    expect(scheduled.textContent).toContain("daily");
    expect(scheduled.textContent).toContain("예약");
    expect(scheduled.textContent).toContain("2.14 GB");

    const failed = rowWith(table, "12-06 02:00");
    expect(failed.textContent).toContain("실패");
    expect(failed.textContent).toContain("-");

    expect(rowWith(table, "12-05 02:00").textContent).toContain("812 MB");
  });

  test("실패한 줄 아래에 까닭이 서고 자리가 모자란 때는 필요한 자리와 남은 자리가 든다", async () => {
    serving({ list: aBackupList(aMixedBackups()) });
    await open();

    expect(
      screen.getByText("백업 볼륨에 남은 자리가 모자랍니다(필요 2.20 GB, 남은 자리 1.10 GB)."),
    ).toBeTruthy();
  });

  test("실패 까닭 여섯 문장이 모두 보인다", async () => {
    const codes = [
      ["database_unreachable", "데이터베이스에 연결하지 못했습니다."],
      ["dump_failed", "데이터베이스를 떠내지 못했습니다."],
      ["blob_copy_failed", "원본 파일을 읽지 못했습니다."],
      ["write_failed", "백업 볼륨에 쓰지 못했습니다."],
      ["interrupted", "백업이 끝나기 전에 끊겼습니다."],
    ] as const;
    serving({
      list: aBackupList(
        codes.map(([code], index) =>
          aFailedBackup({
            started_at: `2026-12-0${String(index + 1)}T17:00:00Z`,
            failure: { code, required_bytes: null, free_bytes: null },
          }),
        ),
      ),
    });
    await open();

    for (const [, sentence] of codes) {
      expect(screen.getByText(sentence)).toBeTruthy();
    }
  });

  test("만드는 중인 줄은 백업 중 배지가 서고 삭제 메뉴가 없다", async () => {
    serving({ list: aBackupList([aRunningBackup(), aBackup()]) });
    const table = await open();

    const running = rowWith(table, "12-07 13:00");
    expect(running.textContent).toContain("백업 중");
    expect(within(running).queryByRole("button")).toBeNull();
    expect(
      within(rowWith(table, "12-07 02:00")).getByRole("button", { name: /백업의 동작/ }),
    ).toBeTruthy();
  });

  test("백업이 하나도 없으면 빈 목록 한 줄이 서고 표는 없다", async () => {
    serving({ list: aBackupList([], { total_count: 0 }) });
    signedIn({ name: "ops-lead" });
    renderPage(<BackupsPage />);

    expect(await screen.findByText("아직 백업이 없습니다.")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "백업 목록, 최근 것부터" })).toBeNull();
  });

  test("읽는 동안에는 읽는 중 표시가 서고 머리는 이미 있다", async () => {
    serving();
    network.use(http.get(api("/admin/backups"), () => new Promise<Response>(() => undefined)));
    signedIn({ name: "ops-lead" });

    renderPage(<BackupsPage />);

    expect(await screen.findByRole("progressbar", { name: "백업 목록을 읽는 중" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 1, name: "백업" })).toBeTruthy();
    expect(screen.queryByRole("table", { name: "백업 목록, 최근 것부터" })).toBeNull();
  });

  test("한 번도 읽지 못하면 읽지 못한 알림만 서고 지금 백업은 남는다", async () => {
    serving();
    network.use(
      http.get(api("/admin/backups"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500, "req-bk1"), { status: 500 }),
      ),
    );
    signedIn({ name: "ops-lead" });

    renderPage(<BackupsPage />);

    const alert = await screen.findByText("값을 새로 읽지 못했습니다");
    expect(alert.closest("[role=status]")?.textContent).toContain("req-bk1");
    expect(screen.queryByRole("table", { name: "백업 목록, 최근 것부터" })).toBeNull();
    expect(screen.getByRole("button", { name: "지금 백업" })).toBeTruthy();
  });
});

describe("알림", () => {
  test("경고가 없으면 알림이 없다", async () => {
    serving();
    await open();

    expect(screen.queryByText("가장 최근 예약 백업이 실패했습니다")).toBeNull();
    expect(screen.queryByText("예약 백업이 제때 생성되지 않았습니다")).toBeNull();
    expect(screen.queryByText("켜진 백업 예약이 없습니다")).toBeNull();
  });

  test("마지막 백업이 실패했으면 까닭과 할 일이 보인다", async () => {
    serving({
      status: aBackupStatus([
        aBackupWarning({
          kind: "latest_failed",
          code: "no_space",
          required_bytes: 2.2 * GB,
          free_bytes: 1.1 * GB,
        }),
      ]),
    });
    await open();

    const alert = (await screen.findByText("가장 최근 예약 백업이 실패했습니다")).closest(
      "[role=alert]",
    );
    expect(alert?.textContent).toContain("(필요 2.20 GB, 남은 자리 1.10 GB)");
    expect(alert?.textContent).toContain("오래된 백업을 삭제하거나 볼륨을 늘린 뒤");
  });

  test("제때 시작되지 않았으면 작업자를 확인하라고 알린다", async () => {
    serving({
      status: aBackupStatus([aBackupWarning({ kind: "missed", code: null, more: 2 })]),
    });
    await open();

    const alert = (await screen.findByText("예약 백업이 제때 생성되지 않았습니다")).closest(
      "[role=alert]",
    );
    expect(alert?.textContent).toContain("작업자가 떠 있는지 확인하세요.");
    expect(alert?.textContent).toContain("밀린 예약이 2개 더 있습니다.");
  });

  test("켜진 예약이 없을 때 예약이 하나도 없으면 예약을 생성하라고 알린다", async () => {
    serving({
      status: aBackupStatus([
        aBackupWarning({ kind: "none_enabled", schedule_name: null, at: null, code: null }),
      ]),
      scheduleCount: 0,
    });
    await open();

    const alert = (await screen.findByText("켜진 백업 예약이 없습니다")).closest("[role=status]");
    expect(alert?.textContent).toContain("예약을 생성하기 전에는 백업이 저절로 생성되지 않습니다.");
  });

  test("켜진 예약이 없을 때 예약이 있고 모두 꺼졌으면 켜라고 알린다", async () => {
    serving({
      status: aBackupStatus([
        aBackupWarning({ kind: "none_enabled", schedule_name: null, at: null, code: null }),
      ]),
      scheduleCount: 2,
    });
    await open();

    const alert = (await screen.findByText("켜진 백업 예약이 없습니다")).closest("[role=status]");
    expect(alert?.textContent).toContain("꺼 둔 예약은 백업하지 않습니다.");
  });
});

describe("지금 백업", () => {
  test("누르면 백업을 요청하고 세 읽기를 다시 한다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();
    const before = server.reads();

    await user.click(screen.getByRole("button", { name: "지금 백업" }));

    await waitFor(() => {
      expect(server.writes).toEqual(["POST /backups"]);
      expect(server.reads().list).toBe(before.list + 1);
      expect(server.reads().schedules).toBe(before.schedules + 1);
      expect(server.reads().status).toBe(before.status + 1);
    });
  });

  test("이미 백업이 도는 중이면 그렇게 알리고 목록을 다시 읽는다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();
    refusingBackupInProgress();
    const before = server.reads().list;

    await user.click(screen.getByRole("button", { name: "지금 백업" }));

    expect(
      await screen.findByText("이미 백업이 도는 중입니다. 끝난 뒤에 다시 누르세요."),
    ).toBeTruthy();
    await waitFor(() => {
      expect(server.reads().list).toBe(before + 1);
    });
  });

  test("도는 백업이 있으면 지금 백업이 꺼지고 안내가 선다", async () => {
    serving({ list: aBackupList([aRunningBackup(), aBackup()]) });
    await open();

    expect(screen.getByText("백업하는 중입니다. 끝나면 새로 고치세요.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "지금 백업" }).hasAttribute("disabled")).toBe(true);
  });

  test("도는 백업이 없으면 안내가 없고 단추가 켜져 있다", async () => {
    serving();
    await open();

    expect(screen.queryByText("백업하는 중입니다. 끝나면 새로 고치세요.")).toBeNull();
    expect(screen.getByRole("button", { name: "지금 백업" }).hasAttribute("disabled")).toBe(false);
  });

  test("요청이 실패하면 까닭을 알린다", async () => {
    const user = userEvent.setup();
    serving();
    await open();
    network.use(
      http.post(api("/admin/backups"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500, "req-bk2"), { status: 500 }),
      ),
    );

    await user.click(screen.getByRole("button", { name: "지금 백업" }));

    expect(await screen.findByText("백업을 시작하지 못했습니다")).toBeTruthy();
  });
});

describe("새로 고침", () => {
  test("누르면 목록과 상태와 예약을 다시 읽는다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();
    const before = server.reads();

    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    await waitFor(() => {
      expect(server.reads().list).toBe(before.list + 1);
      expect(server.reads().schedules).toBe(before.schedules + 1);
      expect(server.reads().status).toBe(before.status + 1);
    });
  });

  test("다시 읽다 실패하면 마지막 목록을 둔 채 알린다", async () => {
    const user = userEvent.setup();
    serving();
    const table = await open();
    network.use(
      http.get(api("/admin/backups"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500, "req-bk3"), { status: 500 }),
      ),
    );

    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    expect(await screen.findByText("값을 새로 읽지 못했습니다")).toBeTruthy();
    expect(table.isConnected).toBe(true);
  });
});

describe("더 보기", () => {
  test("읽지 않은 줄이 남았으면 마지막 파일 줄의 이름을 after 로 주어 잇는다", async () => {
    const user = userEvent.setup();
    const first = [
      aBackup(),
      aBackup({
        name: "rag-engine-20261205T170000Z-daily.backup",
        started_at: "2026-12-05T17:00:00Z",
      }),
    ];
    const next = aBackup({
      name: "rag-engine-20261204T170000Z-daily.backup",
      started_at: "2026-12-04T17:00:00Z",
    });
    const server = serving({
      list: aBackupList(first, { total_count: 3 }),
      pages: { "rag-engine-20261205T170000Z-daily.backup": [next] },
    });
    const table = await open();
    expect(within(table).queryByText("rag-engine-20261204T170000Z-daily.backup")).toBeNull();

    await user.click(screen.getByRole("button", { name: "더 보기" }));

    expect(await within(table).findByText("rag-engine-20261204T170000Z-daily.backup")).toBeTruthy();
    expect(server.afters).toContain("rag-engine-20261205T170000Z-daily.backup");
    expect(screen.queryByRole("button", { name: "더 보기" })).toBeNull();
  });

  test("모두 읽었으면 더 보기가 없다", async () => {
    serving({ list: aBackupList([aBackup()]) });
    await open();

    expect(screen.queryByRole("button", { name: "더 보기" })).toBeNull();
  });
});

describe("삭제", () => {
  async function openDelete(
    user: ReturnType<typeof userEvent.setup>,
    table: HTMLElement,
    text: string,
  ) {
    await user.click(within(rowWith(table, text)).getByRole("button", { name: /백업의 동작/ }));
    await user.click(screen.getByRole("menuitem", { name: "삭제" }));
    return screen.findByRole("dialog", { name: "백업을 삭제합니다" });
  }

  test("확인 창이 어느 백업인지 보이고 확인하면 지운 뒤 목록을 다시 읽는다", async () => {
    const user = userEvent.setup();
    const server = serving({ list: aBackupList([aManualBackup(), aBackup()]) });
    const table = await open();
    const before = server.reads().list;

    const dialog = await openDelete(user, table, "12-07 02:00");
    expect(dialog.textContent).toContain("12-07 02:00");
    expect(dialog.textContent).toContain("daily 예약");
    expect(dialog.textContent).toContain("2.14 GB");
    expect(dialog.textContent).toContain("rag-engine-20261206T170000Z-daily.backup");
    expect(dialog.textContent).toContain("백업 볼륨에서 이 파일을 삭제합니다. 되돌릴 수 없습니다.");

    await user.click(within(dialog).getByRole("button", { name: "백업 삭제" }));

    await waitFor(() => {
      expect(server.writes).toEqual(["DELETE /backups/rag-engine-20261206T170000Z-daily.backup"]);
      expect(server.reads().list).toBe(before + 1);
      expect(screen.queryByRole("dialog")).toBeNull();
      // 다시 읽은 목록이 화면에 반영된 뒤에야 지운 줄이 사라지므로 같은 기다림 안에서 본다.
      expect(screen.queryByText("rag-engine-20261206T170000Z-daily.backup")).toBeNull();
    });
  });

  test("취소하면 아무것도 지우지 않는다", async () => {
    const user = userEvent.setup();
    const server = serving({ list: aBackupList([aManualBackup(), aBackup()]) });
    const table = await open();

    const dialog = await openDelete(user, table, "12-07 02:00");
    await user.click(within(dialog).getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.writes).toEqual([]);
  });

  test("그 백업이 이미 없으면 창 안에 알리고 창을 닫지 않는다", async () => {
    const user = userEvent.setup();
    serving({ list: aBackupList([aManualBackup(), aBackup()]) });
    const table = await open();
    const dialog = await openDelete(user, table, "12-07 02:00");
    network.use(
      http.delete(api("/admin/backups/:name"), () =>
        HttpResponse.json(problem("backup_not_found", "없는 백업입니다", 404, "req-bk4"), {
          status: 404,
        }),
      ),
    );

    await user.click(within(dialog).getByRole("button", { name: "백업 삭제" }));

    expect(await within(dialog).findByText("백업을 삭제하지 못했습니다")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "백업을 삭제합니다" })).toBeTruthy();
  });

  test("그 사이 만드는 중이 됐으면 창 안에 알리고 창을 닫지 않는다", async () => {
    const user = userEvent.setup();
    serving({ list: aBackupList([aManualBackup(), aBackup()]) });
    const table = await open();
    const dialog = await openDelete(user, table, "12-07 02:00");
    network.use(
      http.delete(api("/admin/backups/:name"), () =>
        HttpResponse.json(problem("backup_in_progress", "만드는 중입니다", 409, "req-bk5"), {
          status: 409,
        }),
      ),
    );

    await user.click(within(dialog).getByRole("button", { name: "백업 삭제" }));

    expect(
      await within(dialog).findByText("지금 만들고 있는 백업입니다. 끝난 뒤에 지울 수 있습니다."),
    ).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "백업을 삭제합니다" })).toBeTruthy();
  });

  test("실패 기록의 확인 창은 파일이 없다고 알린다", async () => {
    const user = userEvent.setup();
    serving({ list: aBackupList([aManualBackup(), aFailedBackup()]) });
    const table = await open();

    const dialog = await openDelete(user, table, "12-06 02:00");

    expect(dialog.textContent).toContain("목록에서 이 실패 기록을 삭제합니다.");
  });
});

describe("복원 칸", () => {
  test("접혀 있고 펴면 차례마다 명령과 복사 단추가 있다", async () => {
    const user = userEvent.setup();
    serving({ list: aBackupList([aManualBackup(), aBackup()]) });
    await open();

    const details = screen.getByText("복원하는 법 보기").closest("details");
    expect(details?.open).toBe(false);

    await user.click(screen.getByText("복원하는 법 보기"));

    expect(details?.open).toBe(true);
    expect(screen.getAllByRole("button", { name: "명령 복사" })).toHaveLength(5);
    expect(
      screen.getByText(
        "docker compose cp server:/backups/rag-engine-20261207T033000Z-now.backup ./",
      ),
    ).toBeTruthy();
    expect(screen.getByText("docker compose stop server worker admin")).toBeTruthy();
    expect(
      screen.getByText(
        "docker compose run --rm --no-deps server rag-engine backup restore rag-engine-20261207T033000Z-now.backup",
      ),
    ).toBeTruthy();
    expect(screen.getByText("docker compose up -d --wait")).toBeTruthy();
    expect(
      screen.getByText("docker compose exec server rag-engine rotate-signing-key"),
    ).toBeTruthy();
  });

  test("파일 이름은 가장 최근에 다 된 백업이고 실패한 줄이나 만드는 중인 줄은 건너뛴다", async () => {
    serving({
      list: aBackupList([
        aRunningBackup(),
        aFailedBackup(),
        aBackup({ name: "rag-engine-20261031T170000Z-daily.backup" }),
      ]),
    });
    await open();

    expect(
      screen.getByText(
        "docker compose cp server:/backups/rag-engine-20261031T170000Z-daily.backup ./",
      ),
    ).toBeTruthy();
  });

  test("다 된 백업이 없으면 파일 이름 자리가 그대로 보인다", async () => {
    serving({ list: aBackupList([aFailedBackup()]) });
    await open();

    expect(screen.getByText("docker compose cp server:/backups/<파일 이름> ./")).toBeTruthy();
    expect(
      screen.getByText(
        "docker compose run --rm --no-deps server rag-engine backup restore <파일 이름>",
      ),
    ).toBeTruthy();
  });

  test("복원한 뒤 할 일 다섯과 비밀 파일 알림이 있고 내려받기와 올리기 길은 없다", async () => {
    serving();
    await open();

    expect(screen.getByRole("heading", { level: 3, name: "복원한 뒤 할 일" })).toBeTruthy();
    const todo = screen.getByRole("heading", {
      level: 3,
      name: "복원한 뒤 할 일",
    }).nextElementSibling;
    expect(todo?.querySelectorAll("li")).toHaveLength(5);
    // 복원한 서버는 평가 일정을 끈다(eval-screen 명세 "복원과 백업").
    expect(todo?.querySelectorAll("li")[2]?.textContent).toBe(
      "평가 일정은 모두 꺼집니다. 검색 평가에서 평가 세트와 지식베이스의 화면마다 일정을 본 뒤 켜세요.",
    );
    // 백업한 뒤에 만든 토큰은 사라진다(api-port-and-reader-token 명세 "백업을 복원한 뒤").
    expect(todo?.querySelectorAll("li")[4]?.textContent).toBe(
      "백업한 뒤에 막은 계정과 회수한 인증 토큰이 되살아납니다. 다시 막거나 회수하세요. 백업한 뒤에 발급한 인증 토큰은 사라집니다. 다시 발급해 그 토큰을 쓰던 프로그램에 적으세요.",
    );
    const secret = screen.getByText("백업 파일은 비밀 파일입니다").closest("[role=status]");
    expect(secret?.textContent).toContain(
      "출처를 아는 백업만 복원하세요. 복원은 백업 파일에 든 내용을 데이터베이스에서 실행합니다.",
    );
    expect(screen.queryByRole("button", { name: /내려받기|올리기|업로드|다운로드/ })).toBeNull();
    expect(screen.queryByRole("link", { name: /내려받기|올리기|업로드|다운로드/ })).toBeNull();
    expect(screen.queryByText(/다른 서버/)).toBeNull();
  });

  test("명령 복사를 누르면 클립보드에 넣고 알린다", async () => {
    const user = userEvent.setup();
    serving({ list: aBackupList([aBackup()]) });
    await open();
    await user.click(screen.getByText("복원하는 법 보기"));

    await user.click(screen.getAllByRole("button", { name: "명령 복사" })[1] ?? document.body);

    expect(await screen.findByText("복사했습니다")).toBeTruthy();
    expect(await navigator.clipboard.readText()).toBe("docker compose stop server worker admin");
  });
});
