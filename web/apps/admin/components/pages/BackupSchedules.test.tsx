// 백업 화면의 예약 표와 생성·수정·삭제 창(backup-upgrade 명세 "백업 예약", "화면", 티켓 14). 화면을 jsdom 에 그리고 HTTP 만 MSW 가
// 받는다. 예약 표의 칸, 켜고 끄기, 생성·수정·삭제 창의 칸과 요청 본문, 서버가 거절한 값이 그 칸에 보이는 것, 일정을 고르는 동안
// 보이는 풀이와 다음 실행 세 번을 본다. 입력이 멈춘 뒤에 한 번만 묻는 시간 규칙은 훅 시험(`preview.test.tsx`)이 가짜 시계로 본다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { NAME_INVALID, NAME_RESERVED, RETENTION_INVALID } from "../../format/backupSchedule";
import { aBackup, aBackupList, aBackupSchedule, aMixedSchedules } from "../../testing/backups";
import {
  type BackupServer,
  refusingSchedule,
  type Served,
  serveBackups,
} from "../../testing/backupServer";
import { aBackupStatus, aBackupWarning } from "../../testing/dashboard";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { BackupsPage } from "./BackupsPage";

function serving(served?: Served): BackupServer {
  signedIn({ name: "ops-lead" });
  return serveBackups(served);
}

/** 백업 화면을 열고 예약 표가 서기를 기다린다. */
async function open() {
  renderPage(<BackupsPage />);
  await screen.findByRole("heading", { level: 1, name: "백업" });
  return screen.findByRole("table", { name: "백업 예약 목록" });
}

function rowWith(table: HTMLElement, text: string): HTMLElement {
  const row = within(table)
    .getAllByRole("row")
    .find((candidate) => candidate.textContent.includes(text));
  if (row === undefined) {
    throw new Error(`줄이 없습니다: ${text}`);
  }
  return row;
}

/** 일정 미리 보기를 뺀, 화면이 보낸 예약 쓰기 요청들. */
function writesOf(server: BackupServer) {
  return server.scheduleCalls.filter((call) => !call.path.endsWith("/backup-schedule-previews"));
}

function previewsOf(server: BackupServer) {
  return server.scheduleCalls.filter((call) => call.path.endsWith("/backup-schedule-previews"));
}

describe("예약 표", () => {
  test("머리 칸 여섯과 예약 개수가 보인다", async () => {
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    expect(screen.getByRole("heading", { level: 2, name: "백업 예약" })).toBeTruthy();
    expect(screen.getByText("3개")).toBeTruthy();
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((cell) => cell.textContent),
    ).toEqual(["이름과 켜기", "일정", "보관 개수", "다음 실행", "마지막 백업", "동작"]);
  });

  test("켜진 예약은 켜짐 스위치와 풀이와 cron 표현식, 다음 실행, 마지막 백업이 보인다", async () => {
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    const daily = rowWith(table, "daily");
    expect(within(daily).getByRole<HTMLInputElement>("switch", { name: "daily" }).checked).toBe(
      true,
    );
    expect(daily.textContent).toContain("매일 02:00");
    expect(daily.textContent).toContain("0 2 * * *");
    expect(daily.textContent).toContain("7개");
    expect(daily.textContent).toContain("12-08 02:00");
    expect(daily.textContent).toContain("12-07 02:00");
    expect(daily.textContent).toContain("성공");
  });

  test("꺼진 예약은 다음 실행 칸에 꺼짐이 선다", async () => {
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    const weekly = rowWith(table, "weekly");
    expect(within(weekly).getByRole<HTMLInputElement>("switch", { name: "weekly" }).checked).toBe(
      false,
    );
    expect(weekly.textContent).toContain("매주 일요일 03:00");
    expect(weekly.textContent).toContain("4개");
    // 스위치의 상태 글과 다음 실행 칸, 둘이 꺼짐이다.
    expect(within(weekly).getAllByText("꺼짐")).toHaveLength(2);
  });

  test("풀이가 없는 표현식은 cron 만 보이고 마지막 백업이 실패면 실패 배지가 선다", async () => {
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    const raw = rowWith(table, "hourly-check");
    expect(raw.textContent).toContain("15 */6 * * 1-5");
    expect(raw.textContent).not.toContain("매일");
    expect(raw.textContent).not.toContain("마다");
    expect(raw.textContent).toContain("12-07 14:15");
    expect(raw.textContent).toContain("실패");
  });

  test("모두 꺼진 예약은 스위치가 모두 꺼져 있고 다음 실행 칸이 모두 꺼짐이다", async () => {
    serving({
      schedules: aMixedSchedules().map((schedule) => ({
        ...schedule,
        enabled: false,
        next_run_at: null,
      })),
    });
    const table = await open();

    const switches = within(table).getAllByRole<HTMLInputElement>("switch");
    expect(switches).toHaveLength(3);
    for (const item of switches) {
      expect(item.checked).toBe(false);
    }
    // 줄마다 스위치의 상태 글과 다음 실행 칸, 둘이 꺼짐이다.
    expect(within(table).getAllByText("꺼짐")).toHaveLength(6);
  });

  test("마지막 백업이 없으면 그 칸이 빈다", async () => {
    serving({ schedules: [aBackupSchedule({ last_backup: null, backup_count: 0 })] });
    const table = await open();

    const row = rowWith(table, "daily");
    expect(row.textContent).not.toContain("성공");
    expect(row.textContent).not.toContain("실패");
  });

  test("서버가 준 차례 그대로 이름순이고 쪽을 나누지 않는다", async () => {
    serving({
      schedules: ["a", "b", "c", "d", "e", "f", "g"].map((name) => aBackupSchedule({ name })),
    });
    const table = await open();

    const names = within(table)
      .getAllByRole("switch")
      .map((input) => input.getAttribute("aria-labelledby"))
      .map((id) => (id === null ? "" : (document.getElementById(id)?.textContent ?? "")));
    expect(names).toEqual(["a", "b", "c", "d", "e", "f", "g"]);
    expect(screen.queryByRole("button", { name: /더 보기|다음 쪽/ })).toBeNull();
  });

  test("알림과 백업 목록 사이에 선다", async () => {
    serving({
      schedules: aMixedSchedules(),
      status: aBackupStatus([aBackupWarning({ kind: "missed", code: null, more: 0 })]),
    });
    await open();

    const alert = screen.getByText("예약 백업이 제때 생성되지 않았습니다");
    const schedules = screen.getByRole("heading", { level: 2, name: "백업 예약" });
    const backups = screen.getByRole("heading", { level: 2, name: "백업 목록" });
    expect(
      alert.compareDocumentPosition(schedules) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      schedules.compareDocumentPosition(backups) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  test("표 아래에 보관 정리의 범위를 알린다", async () => {
    serving();
    await open();

    expect(
      screen.getByText(
        "예약은 자기가 생성한 백업만 보관 개수만큼 남기고 오래된 것부터 삭제합니다. 지금 백업과 명령으로 생성한 백업은 손으로 삭제할 때까지 남습니다.",
      ),
    ).toBeTruthy();
  });

  test("예약이 하나도 없으면 빈 상태가 서고 표는 없다", async () => {
    serving({ schedules: [] });
    renderPage(<BackupsPage />);

    expect(await screen.findByText("백업 예약이 없습니다")).toBeTruthy();
    expect(
      screen.getByText("예약을 생성하면 정한 때마다 백업하고 최근 것부터 보관 개수만큼 남깁니다."),
    ).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "예약 생성" })).toHaveLength(1);
    expect(screen.queryByRole("table", { name: "백업 예약 목록" })).toBeNull();
  });

  test("복원 칸이 따르라고 한 일(예약과 보관 개수를 본 뒤 켜기)을 이 표에서 할 수 있다", async () => {
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    // 복원 칸의 글이 가리키는 것: 이 화면에서 예약과 보관 개수를 보고 켠다.
    expect(
      screen.getByText("백업 예약은 모두 꺼집니다. 이 화면에서 예약과 보관 개수를 본 뒤 켜세요."),
    ).toBeTruthy();
    expect(within(table).getByRole("columnheader", { name: "보관 개수" })).toBeTruthy();
    expect(within(table).getByRole("switch", { name: "weekly" })).toBeTruthy();
  });

  test("도는 백업이 있어도 예약 표는 그대로 보인다", async () => {
    serving({
      schedules: aMixedSchedules(),
      list: aBackupList([aBackup({ status: "running", name: null, size_bytes: null })]),
    });
    const table = await open();

    expect(within(table).getAllByRole("switch")).toHaveLength(3);
  });
});

describe("켜고 끄기", () => {
  test("꺼진 예약의 스위치를 누르면 켜고 예약을 다시 읽는다", async () => {
    const user = userEvent.setup();
    const server = serving({ schedules: aMixedSchedules() });
    const table = await open();
    const before = server.reads().schedules;

    await user.click(within(rowWith(table, "weekly")).getByRole("switch", { name: "weekly" }));

    await waitFor(() => {
      expect(writesOf(server)).toEqual([
        { method: "POST", path: "/api/v1/admin/backup-schedules/weekly/enable", body: null },
      ]);
      expect(server.reads().schedules).toBe(before + 1);
      const weekly = rowWith(table, "weekly");
      expect(within(weekly).getByRole<HTMLInputElement>("switch", { name: "weekly" }).checked).toBe(
        true,
      );
      expect(weekly.textContent).toContain("12-08 02:00");
    });
  });

  test("켜진 예약의 스위치를 누르면 끄고 다음 실행이 꺼짐이 된다", async () => {
    const user = userEvent.setup();
    const server = serving({ schedules: aMixedSchedules() });
    const table = await open();

    await user.click(within(rowWith(table, "daily")).getByRole("switch", { name: "daily" }));

    await waitFor(() => {
      expect(writesOf(server)).toEqual([
        { method: "POST", path: "/api/v1/admin/backup-schedules/daily/disable", body: null },
      ]);
      expect(within(rowWith(table, "daily")).getAllByText("꺼짐")).toHaveLength(2);
    });
  });

  test("이미 없는 예약이면 알리고 목록을 다시 읽는다", async () => {
    const user = userEvent.setup();
    const server = serving({ schedules: aMixedSchedules() });
    const table = await open();
    const before = server.reads().schedules;
    network.use(
      http.post(api("/admin/backup-schedules/:name/enable"), () =>
        HttpResponse.json(problem("backup_schedule_not_found", "없는 예약입니다", 404), {
          status: 404,
        }),
      ),
    );

    await user.click(within(rowWith(table, "weekly")).getByRole("switch", { name: "weekly" }));

    expect(await screen.findByText("예약을 켜거나 끄지 못했습니다")).toBeTruthy();
    expect(screen.getByText("그 예약이 이미 없습니다. 목록을 새로 고쳐 보세요.")).toBeTruthy();
    await waitFor(() => {
      expect(server.reads().schedules).toBe(before + 1);
    });
  });

  test("켜고 끄는 요청이 가는 동안 그 줄의 스위치는 막히고 끝나면 풀린다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.post(api("/admin/backup-schedules/:name/enable"), async () => {
        await gate;
        return HttpResponse.json(aBackupSchedule({ name: "weekly", enabled: true }));
      }),
    );

    await user.click(within(rowWith(table, "weekly")).getByRole("switch", { name: "weekly" }));

    await waitFor(() => {
      expect(
        within(rowWith(table, "weekly")).getByRole("switch", { name: "weekly" }),
      ).toHaveProperty("disabled", true);
    });
    expect(within(rowWith(table, "daily")).getByRole("switch", { name: "daily" })).toHaveProperty(
      "disabled",
      false,
    );

    release();

    await waitFor(() => {
      expect(
        within(rowWith(table, "weekly")).getByRole("switch", { name: "weekly" }),
      ).toHaveProperty("disabled", false);
    });
  });
});

describe("생성 창", () => {
  async function openCreate(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("button", { name: "예약 생성" }));
    return within(await screen.findByRole("dialog", { name: "백업 예약 생성" }));
  }

  test("칸은 이름, 일정, 보관 개수, 생성한 뒤 바로 켜기이고 일정 없음은 없다", async () => {
    const user = userEvent.setup();
    serving();
    await open();

    const dialog = await openCreate(user);

    expect(dialog.getByRole("textbox", { name: "이름" })).toBeTruthy();
    expect(
      dialog.getByText(
        "영문 소문자, 숫자, - 로 짓습니다. 백업 목록의 생성 방법과 파일 이름에 쓰입니다.",
      ),
    ).toBeTruthy();
    expect(dialog.getByRole("radio", { name: "매일" })).toBeTruthy();
    expect(dialog.getByRole("radio", { name: "매주" })).toBeTruthy();
    expect(dialog.getByRole("radio", { name: "정해 둔 간격마다" })).toBeTruthy();
    expect(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" })).toBeTruthy();
    expect(dialog.queryByRole("radio", { name: "일정 없음" })).toBeNull();
    expect(dialog.getByRole<HTMLInputElement>("textbox", { name: "보관 개수" }).value).toBe("7");
    expect(
      dialog.getByRole<HTMLInputElement>("switch", { name: "생성한 뒤 바로 켜기" }).checked,
    ).toBe(true);
    expect(dialog.getByRole("button", { name: "생성" })).toBeTruthy();
    expect(dialog.getByRole("button", { name: "취소" })).toBeTruthy();
  });

  test("이름을 적고 생성하면 일정과 보관 개수와 켜짐을 보내고 표에 다음 실행과 함께 선다", async () => {
    const user = userEvent.setup();
    const server = serving();
    const table = await open();
    const before = server.reads().schedules;

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "nightly");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(server.reads().schedules).toBe(before + 1);
      expect(rowWith(table, "nightly").textContent).toContain("12-08 02:00");
    });
    expect(writesOf(server)).toEqual([
      {
        method: "POST",
        path: "/api/v1/admin/backup-schedules",
        body: { name: "nightly", schedule: "0 2 * * *", retention: 7, enabled: true },
      },
    ]);
  });

  test("생성한 뒤 바로 켜기를 끄면 꺼진 채 만든다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "paused");
    await user.click(dialog.getByRole("switch", { name: "생성한 뒤 바로 켜기" }));
    await user.click(dialog.getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(writesOf(server)[0]?.body).toEqual({
        name: "paused",
        schedule: "0 2 * * *",
        retention: 7,
        enabled: false,
      });
    });
  });

  test("고른 틀이 표현식으로 바뀌어 간다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "weekdays");
    await user.click(dialog.getByRole("radio", { name: "정해 둔 간격마다" }));
    await user.click(dialog.getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(writesOf(server)[0]?.body).toMatchObject({
        name: "weekdays",
        schedule: "0 */6 * * *",
      });
    });
  });

  test("보관 개수를 바꾸어 보낸다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "keep-more");
    const retention = dialog.getByRole("textbox", { name: "보관 개수" });
    await user.clear(retention);
    await user.type(retention, "30");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(writesOf(server)[0]?.body).toMatchObject({ retention: 30 });
    });
  });

  test("이름 꼴이 맞지 않으면 서버에 보내지 않고 이름 칸에 규칙을 알린다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "Bad Name");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    expect(await dialog.findByText(NAME_INVALID)).toBeTruthy();
    expect(dialog.getByRole("textbox", { name: "이름" }).getAttribute("aria-invalid")).toBe("true");
    expect(writesOf(server)).toEqual([]);
  });

  test("now 와 command 는 예약어라고 알린다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "now");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    expect(await dialog.findByText(NAME_RESERVED)).toBeTruthy();
    expect(writesOf(server)).toEqual([]);
  });

  test("보관 개수가 1에서 100 사이의 정수가 아니면 그 칸에 알린다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "keep");
    const retention = dialog.getByRole("textbox", { name: "보관 개수" });
    for (const bad of ["0", "101", "abc", ""]) {
      await user.clear(retention);
      if (bad !== "") {
        await user.type(retention, bad);
      }
      await user.click(dialog.getByRole("button", { name: "생성" }));
      expect(await dialog.findByText(RETENTION_INVALID)).toBeTruthy();
    }
    expect(writesOf(server)).toEqual([]);
  });

  test("서버가 이름이 겹친다고 하면 이름 칸에 알리고 창은 그대로다", async () => {
    const user = userEvent.setup();
    serving();
    await open();

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "daily");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    expect(
      await dialog.findByText("같은 이름의 예약이 이미 있습니다. 다른 이름으로 생성하세요."),
    ).toBeTruthy();
    expect(dialog.getByRole("textbox", { name: "이름" }).getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByRole("dialog", { name: "백업 예약 생성" })).toBeTruthy();
  });

  test("서버가 이름을 거절하면(422) 이름 칸에 사람의 말로 알린다", async () => {
    const user = userEvent.setup();
    serving();
    await open();
    refusingSchedule("post", "/admin/backup-schedules", [
      { loc: ["body", "name"], type: "reserved_name", msg: "english" },
    ]);

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "valid-name");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    expect(await dialog.findByText(NAME_RESERVED)).toBeTruthy();
  });

  test("서버가 일정을 거절하면(invalid_schedule) 그 글이 일정 칸 아래에 선다", async () => {
    const user = userEvent.setup();
    serving();
    await open();
    refusingSchedule("post", "/admin/backup-schedules", [
      { loc: ["body", "schedule"], type: "invalid_schedule", msg: "분 칸의 값이 범위를 벗어났다" },
    ]);

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "bad-cron");
    await user.click(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await user.type(dialog.getByRole("textbox", { name: "cron 표현식" }), "99 2 * * *");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    const cron = dialog.getByRole("textbox", { name: "cron 표현식" });
    await waitFor(() => {
      expect(cron.getAttribute("aria-invalid")).toBe("true");
    });
    expect(dialog.getAllByText("분 칸의 값이 범위를 벗어났다").length).toBeGreaterThan(0);
  });

  test("그 밖의 실패는 창 안의 알림으로 보인다", async () => {
    const user = userEvent.setup();
    serving();
    await open();
    network.use(
      http.post(api("/admin/backup-schedules"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500, "req-s1"), { status: 500 }),
      ),
    );

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "nightly");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    expect(await dialog.findByText("예약을 생성하지 못했습니다")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "백업 예약 생성" })).toBeTruthy();
  });

  test("요청이 가는 동안은 취소도 Esc 도 창을 닫지 못하고 끝나면 닫힌다", async () => {
    const user = userEvent.setup();
    serving();
    await open();
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.post(api("/admin/backup-schedules"), async () => {
        await gate;
        return HttpResponse.json(aBackupSchedule({ name: "nightly" }), { status: 201 });
      }),
    );

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "nightly");
    await user.click(dialog.getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(dialog.getByRole("button", { name: "취소" })).toHaveProperty("disabled", true);
    });
    await user.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "백업 예약 생성" })).toBeTruthy();

    release();

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  test("취소하면 아무것도 보내지 않고 닫는다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "nightly");
    await user.click(dialog.getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(writesOf(server)).toEqual([]);
  });
});

describe("일정을 고르는 동안", () => {
  async function openCreate(user: ReturnType<typeof userEvent.setup>) {
    await user.click(screen.getByRole("button", { name: "예약 생성" }));
    return within(await screen.findByRole("dialog", { name: "백업 예약 생성" }));
  }

  test("고른 일정의 풀이 한 줄과 다음 실행 세 번이 서버의 시간대로 보인다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);

    expect(await dialog.findByText("매일 02:00에 백업합니다.")).toBeTruthy();
    const next = await dialog.findByRole("list", { name: "다음 실행" });
    expect(
      within(next)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["12-08 02:00", "12-09 02:00", "12-10 02:00"]);
    expect(previewsOf(server)[0]?.body).toEqual({ schedule: "0 2 * * *" });
  });

  test("매주를 고르면 풀이가 바뀐다", async () => {
    const user = userEvent.setup();
    serving();
    await open();

    const dialog = await openCreate(user);
    await user.click(dialog.getByRole("radio", { name: "매주" }));

    expect(await dialog.findByText("매주 월요일 03:00에 백업합니다.")).toBeTruthy();
  });

  test("정해 둔 간격이면 간격의 풀이가 보인다", async () => {
    const user = userEvent.setup();
    serving();
    await open();

    const dialog = await openCreate(user);
    await user.click(dialog.getByRole("radio", { name: "정해 둔 간격마다" }));

    expect(await dialog.findByText("6시간마다 백업합니다.")).toBeTruthy();
  });

  test("매달 며칠 꼴의 표현식도 풀이가 있다", async () => {
    const user = userEvent.setup();
    serving();
    await open();

    const dialog = await openCreate(user);
    await user.click(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await user.type(dialog.getByRole("textbox", { name: "cron 표현식" }), "0 4 1 * *");

    expect(await dialog.findByText("매달 1일 04:00에 백업합니다.")).toBeTruthy();
  });

  test("풀이가 없는 표현식은 풀이 줄을 비우고 다음 실행만 보인다", async () => {
    const user = userEvent.setup();
    serving();
    await open();

    const dialog = await openCreate(user);
    await user.click(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await user.type(dialog.getByRole("textbox", { name: "cron 표현식" }), "15 */6 * * 1-5");

    expect(await dialog.findByRole("list", { name: "다음 실행" })).toBeTruthy();
    expect(dialog.queryByText(/에 백업합니다\./)).toBeNull();
  });

  test("다섯 칸이 아니면 서버에 묻지 않고 칸 수를 알린다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await dialog.findByRole("list", { name: "다음 실행" });
    await user.click(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    const asked = previewsOf(server).length;
    await user.type(dialog.getByRole("textbox", { name: "cron 표현식" }), "0 4 1 *");

    expect(await dialog.findByText("다섯 칸이어야 합니다. 지금은 네 칸입니다.")).toBeTruthy();
    expect(previewsOf(server)).toHaveLength(asked);
  });

  test("이어 쓰는 동안 중간 값을 묻지 않고 멈춘 값으로 묻는다", async () => {
    const user = userEvent.setup();
    const server = serving();
    await open();

    const dialog = await openCreate(user);
    await dialog.findByRole("list", { name: "다음 실행" });
    await user.click(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await user.type(dialog.getByRole("textbox", { name: "cron 표현식" }), "0 5 * * *");
    // 풀이는 입력 즉시 보이고, 서버에 묻는 것은 입력이 멈춘 뒤다.
    await dialog.findByText("매일 05:00에 백업합니다.");
    await waitFor(() => {
      expect(previewsOf(server)).toHaveLength(2);
    });

    expect(previewsOf(server).map((call) => call.body)).toEqual([
      { schedule: "0 2 * * *" },
      { schedule: "0 5 * * *" },
    ]);
  });

  test("서버가 일정을 거절하면(invalid_schedule) 그 글이 칸 아래에 선다", async () => {
    const user = userEvent.setup();
    serving();
    await open();
    network.use(
      http.post(api("/admin/backup-schedule-previews"), () =>
        HttpResponse.json(
          {
            ...problem("validation_error", "입력이 맞지 않습니다", 422),
            errors: [
              {
                loc: ["body", "schedule"],
                type: "invalid_schedule",
                msg: "분 칸의 값이 범위를 벗어났다",
              },
            ],
          },
          { status: 422 },
        ),
      ),
    );

    const dialog = await openCreate(user);
    await user.click(dialog.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await user.type(dialog.getByRole("textbox", { name: "cron 표현식" }), "99 2 * * *");

    expect(await dialog.findByText("분 칸의 값이 범위를 벗어났다")).toBeTruthy();
    expect(dialog.getByRole("textbox", { name: "cron 표현식" }).getAttribute("aria-invalid")).toBe(
      "true",
    );
  });
});

describe("수정 창", () => {
  async function openEdit(
    user: ReturnType<typeof userEvent.setup>,
    table: HTMLElement,
    name: string,
  ) {
    await user.click(
      within(rowWith(table, name)).getByRole("button", { name: `${name} 예약의 동작` }),
    );
    await user.click(screen.getByRole("menuitem", { name: "수정" }));
    return within(await screen.findByRole("dialog", { name: `${name} 예약 수정` }));
  }

  test("메뉴에 수정과 삭제가 있다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    await user.click(
      within(rowWith(table, "daily")).getByRole("button", { name: "daily 예약의 동작" }),
    );

    expect(screen.getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "수정",
      "삭제",
    ]);
  });

  test("이름은 글자로만 보이고 수정할 수 없다고 적혀 있다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    const dialog = await openEdit(user, table, "weekly");

    expect(dialog.queryByRole("textbox", { name: "이름" })).toBeNull();
    expect(dialog.getByText("weekly")).toBeTruthy();
    expect(dialog.getByText("이름은 수정할 수 없습니다.")).toBeTruthy();
    expect(dialog.getByRole<HTMLInputElement>("radio", { name: "매주" }).checked).toBe(true);
    expect(dialog.getByRole<HTMLInputElement>("textbox", { name: "보관 개수" }).value).toBe("4");
    expect(dialog.queryByRole("switch", { name: "생성한 뒤 바로 켜기" })).toBeNull();
    expect(
      dialog.getByText("보관 개수를 줄이면 다음 예약 백업이 끝난 뒤 넘치는 백업이 삭제됩니다."),
    ).toBeTruthy();
  });

  test("저장하면 일정과 보관 개수만 보내고 예약을 다시 읽는다", async () => {
    const user = userEvent.setup();
    const server = serving({ schedules: aMixedSchedules() });
    const table = await open();
    const before = server.reads().schedules;

    const dialog = await openEdit(user, table, "daily");
    const retention = dialog.getByRole("textbox", { name: "보관 개수" });
    await user.clear(retention);
    await user.type(retention, "10");
    await user.click(dialog.getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(server.reads().schedules).toBe(before + 1);
      expect(rowWith(table, "daily").textContent).toContain("10개");
    });
    expect(writesOf(server)).toEqual([
      {
        method: "PATCH",
        path: "/api/v1/admin/backup-schedules/daily",
        body: { schedule: "0 2 * * *", retention: 10 },
      },
    ]);
  });

  test("풀이가 없는 표현식은 직접 쓰기로 열린다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    const dialog = await openEdit(user, table, "hourly-check");

    expect(
      dialog.getByRole<HTMLInputElement>("radio", { name: "직접 쓰기(cron 표현식)" }).checked,
    ).toBe(true);
    expect(dialog.getByRole<HTMLInputElement>("textbox", { name: "cron 표현식" }).value).toBe(
      "15 */6 * * 1-5",
    );
  });

  test("서버가 일정을 거절하면(invalid_schedule) 그 글이 일정 칸 아래에 선다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();
    refusingSchedule("patch", "/admin/backup-schedules/hourly-check", [
      { loc: ["body", "schedule"], type: "invalid_schedule", msg: "시 칸의 값이 범위를 벗어났다" },
    ]);

    const dialog = await openEdit(user, table, "hourly-check");
    await user.click(dialog.getByRole("button", { name: "저장" }));

    expect(await dialog.findByText("시 칸의 값이 범위를 벗어났다")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "hourly-check 예약 수정" })).toBeTruthy();
  });

  test("그 사이 다른 창에서 지운 예약이면 창 안에 알리고 창을 닫지 않는다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();
    const dialog = await openEdit(user, table, "daily");
    network.use(
      http.patch(api("/admin/backup-schedules/:name"), () =>
        HttpResponse.json(problem("backup_schedule_not_found", "없는 예약입니다", 404), {
          status: 404,
        }),
      ),
    );

    await user.click(dialog.getByRole("button", { name: "저장" }));

    expect(
      await dialog.findByText("그 예약이 이미 없습니다. 목록을 새로 고쳐 보세요."),
    ).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "daily 예약 수정" })).toBeTruthy();
  });
});

describe("삭제 확인 창", () => {
  async function openDelete(
    user: ReturnType<typeof userEvent.setup>,
    table: HTMLElement,
    name: string,
  ) {
    await user.click(
      within(rowWith(table, name)).getByRole("button", { name: `${name} 예약의 동작` }),
    );
    await user.click(screen.getByRole("menuitem", { name: "삭제" }));
    return within(await screen.findByRole("dialog", { name: `${name} 예약을 삭제합니다` }));
  }

  test("그 예약이 생성한 백업은 남긴다고 개수와 함께 알린다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    const dialog = await openDelete(user, table, "daily");

    expect(dialog.getByText("이 예약이 생성한 백업 7개는 삭제하지 않고 남깁니다.")).toBeTruthy();
    expect(dialog.getByText(/남은 백업은 더는 저절로 삭제되지 않습니다\./)).toBeTruthy();
    expect(dialog.getByRole("button", { name: "예약 삭제" })).toBeTruthy();
  });

  test("다 된 백업이 0개여도 두 안내가 그대로 선다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();

    const dialog = await openDelete(user, table, "hourly-check");

    expect(dialog.getByText("이 예약이 생성한 백업 0개는 삭제하지 않고 남깁니다.")).toBeTruthy();
    expect(dialog.getByText(/남은 백업은 더는 저절로 삭제되지 않습니다\./)).toBeTruthy();
  });

  test("확인하면 지운 뒤 예약을 다시 읽고 표에서 그 줄이 빠진다", async () => {
    const user = userEvent.setup();
    const server = serving({ schedules: aMixedSchedules() });
    const table = await open();
    const before = server.reads().schedules;

    const dialog = await openDelete(user, table, "weekly");
    await user.click(dialog.getByRole("button", { name: "예약 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(server.reads().schedules).toBe(before + 1);
      expect(within(table).queryByRole("switch", { name: "weekly" })).toBeNull();
    });
    expect(writesOf(server)).toEqual([
      { method: "DELETE", path: "/api/v1/admin/backup-schedules/weekly", body: null },
    ]);
    // 그 예약이 생성한 백업은 이 요청이 건드리지 않는다. 백업 쪽 쓰기는 없다.
    expect(server.writes).toEqual([]);
  });

  test("취소하면 아무것도 지우지 않는다", async () => {
    const user = userEvent.setup();
    const server = serving({ schedules: aMixedSchedules() });
    const table = await open();

    const dialog = await openDelete(user, table, "weekly");
    await user.click(dialog.getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(writesOf(server)).toEqual([]);
  });

  test("이미 없는 예약이면 창 안에 알리고 창을 닫지 않는다", async () => {
    const user = userEvent.setup();
    serving({ schedules: aMixedSchedules() });
    const table = await open();
    const dialog = await openDelete(user, table, "weekly");
    network.use(
      http.delete(api("/admin/backup-schedules/:name"), () =>
        HttpResponse.json(problem("backup_schedule_not_found", "없는 예약입니다", 404), {
          status: 404,
        }),
      ),
    );

    await user.click(dialog.getByRole("button", { name: "예약 삭제" }));

    expect(await dialog.findByText("예약을 삭제하지 못했습니다")).toBeTruthy();
    expect(dialog.getByText("그 예약이 이미 없습니다. 목록을 새로 고쳐 보세요.")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "weekly 예약을 삭제합니다" })).toBeTruthy();
  });
});
