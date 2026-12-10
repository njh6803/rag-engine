// 백업 장면 하나(backup-upgrade 13, 14). 시스템 관리자가 백업 화면을 열어 예약 생성 창으로 예약을 만들고(표에 다음 실행 시각과
// 함께 뜬다) 곧바로 지운 뒤, '지금 백업'을 눌러, 작업자가 만든 백업이 "새로 고침" 뒤 목록에 다 된 것으로 뜨는 것을 보고, 복원
// 칸의 명령에 그 백업의 이름이 들어간 것을 본 뒤 백업을 삭제한다. 실제 서버, 작업자, `next start` 로 띄운 관리자 페이지, 실제
// 중계(`rewrites`)를 지난다. 작업자는 도구(`pg_dump`)를 테스트 데이터베이스 컨테이너 안에서 띄운다(준비 `stack.ts` 가
// `RAG_PG_TOOLS_PREFIX` 를 준다). 이 서버에는 처음에 백업 예약이 없어 "켜진 백업 예약이 없습니다" 알림과 탐색의 경고 세모도 함께
// 본다.

import { expect, test } from "@playwright/test";
import { logIn } from "./screen";

// 작업자가 작업을 꺼내 백업을 만들 때까지 기다리는 시간. 첫 백업은 데이터베이스를 한 번 떠내고 원본 폴더를 묶는다.
const BACKUP_MS = 120_000;

test("시스템 관리자가 지금 백업으로 백업을 만들어 목록에서 보고 복원 명령을 확인한 뒤 삭제한다", async ({
  page,
}) => {
  test.setTimeout(BACKUP_MS + 60_000);
  await page.goto("/backups");
  await logIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "백업" })).toBeVisible();

  // 백업이 하나도 없고 켜진 예약도 없다. 알림과 탐색의 경고 세모가 함께 서고, 예약 칸은 빈 상태다.
  await expect(page.getByText("아직 백업이 없습니다.")).toBeVisible();
  await expect(page.getByText("켜진 백업 예약이 없습니다")).toBeVisible();
  await expect(page.getByText("백업 예약이 없습니다", { exact: true })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "관리자 페이지" });
  await expect(nav.getByRole("link", { name: "백업, 확인 필요" })).toBeVisible();

  // 예약 생성 창으로 예약을 만든다. 일정은 처음 가리키는 매일 02:00이고 바로 켠다. 창이 닫히면 표에 그 예약이 다음 실행 시각과
  // 함께 뜨고, 켜진 예약이 없다는 알림은 사라진다.
  await page.getByRole("button", { name: "예약 생성", exact: true }).click();
  const create = page.getByRole("dialog", { name: "백업 예약 생성" });
  await create.getByRole("textbox", { name: "이름" }).fill("e2e-daily");
  await expect(create.getByText("매일 02:00에 백업합니다.")).toBeVisible();
  await expect(create.getByRole("list", { name: "다음 실행" }).getByRole("listitem")).toHaveCount(
    3,
  );
  await create.getByRole("button", { name: "생성", exact: true }).click();
  await expect(create).toHaveCount(0);
  const schedules = page.getByRole("table", { name: "백업 예약 목록" });
  const schedule = schedules.getByRole("row").filter({ hasText: "e2e-daily" });
  await expect(schedule.getByRole("switch", { name: "e2e-daily" })).toBeChecked();
  await expect(schedule).toContainText("매일 02:00");
  await expect(schedule).toContainText("7개");
  // 다음 실행 칸은 서버가 셈한 시각이다. 날짜는 실행하는 날에 따라 달라 꼴만 본다.
  await expect(schedule.getByRole("cell").nth(3)).toHaveText(/\d\d-\d\d \d\d:\d\d/);
  await expect(page.getByText("켜진 백업 예약이 없습니다")).toHaveCount(0);

  // 예약을 바로 지운다. 예약이 켜져 있는 동안 서버 시각이 02:00을 지나면 작업자가 예약 백업을 넣어 아래의 "성공 행 하나" 단언이
  // 어긋나므로, 켜 둔 시간을 이 몇 줄로 줄인다. 확인 창이 그 예약이 만든 백업은 남긴다고 알리고, 지운 뒤 예약 칸은 빈 상태로
  // 돌아오며 "켜진 백업 예약이 없습니다" 알림이 다시 선다.
  await schedule.getByRole("button", { name: "e2e-daily 예약의 동작" }).click();
  await page.getByRole("menuitem", { name: "삭제" }).click();
  const remove = page.getByRole("dialog", { name: "e2e-daily 예약을 삭제합니다" });
  await expect(remove).toContainText("되돌릴 수 없습니다.");
  await remove.getByRole("button", { name: "예약 삭제", exact: true }).click();
  await expect(remove).toHaveCount(0);
  await expect(page.getByText("백업 예약이 없습니다", { exact: true })).toBeVisible();
  await expect(schedules).toHaveCount(0);
  await expect(page.getByText("켜진 백업 예약이 없습니다")).toBeVisible();

  // 요청을 보내면 작업자가 뒤에서 만든다. 이 화면은 스스로 다시 읽지 않으므로 "새로 고침"을 눌러 보며 기다린다.
  await page.getByRole("button", { name: "지금 백업", exact: true }).click();
  const table = page.getByRole("table", { name: "백업 목록, 최근 것부터" });
  await expect(async () => {
    await page.getByRole("button", { name: "새로 고침", exact: true }).click();
    await expect(table.getByRole("row").filter({ hasText: "성공" })).toHaveCount(1, {
      timeout: 2_000,
    });
  }).toPass({ timeout: BACKUP_MS, intervals: [2_000] });

  const row = table.getByRole("row").filter({ hasText: "성공" });
  await expect(row).toContainText("지금 백업");
  // 칸의 차례는 생성 시각, 생성 방법, 크기, 상태, 파일, 동작이다. 파일은 다섯째 칸이다.
  const name = (await row.getByRole("cell").nth(4).innerText()).trim();
  expect(name).toMatch(/^rag-engine-.+\.backup$/);

  // 복원 칸은 접혀 있다가 펴면 명령에 그 백업의 이름이 들어간다.
  await page.getByText("복원하는 법 보기").click();
  await expect(page.getByText(`docker compose cp server:/backups/${name} ./`)).toBeVisible();
  await expect(
    page.getByText(`docker compose run --rm --no-deps server rag-engine backup restore ${name}`),
  ).toBeVisible();

  // 삭제한다. 확인 창이 어느 백업인지 보이고, 지운 뒤 목록이 비어 처음 모양으로 돌아온다.
  await row.getByRole("button", { name: /백업의 동작/ }).click();
  await page.getByRole("menuitem", { name: "삭제" }).click();
  const dialog = page.getByRole("dialog", { name: "백업을 삭제합니다" });
  await expect(dialog).toContainText(name);
  await dialog.getByRole("button", { name: "백업 삭제", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("아직 백업이 없습니다.")).toBeVisible();
  await expect(table).toHaveCount(0);
});
