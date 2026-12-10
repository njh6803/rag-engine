// 백업 장면 하나(backup-upgrade 13). 시스템 관리자가 백업 화면을 열어 '지금 백업'을 누르고, 작업자가 만든 백업이 "새로 고침" 뒤
// 목록에 다 된 것으로 뜨는 것을 보고, 복원 칸의 명령에 그 백업의 이름이 들어간 것을 본 뒤 삭제한다. 실제 서버, 작업자, `next start`
// 로 띄운 관리자 페이지, 실제 중계(`rewrites`)를 지난다. 작업자는 도구(`pg_dump`)를 테스트 데이터베이스 컨테이너 안에서 띄운다
// (준비 `stack.ts` 가 `RAG_PG_TOOLS_PREFIX` 를 준다). 이 서버에는 백업 예약이 없어 "켜진 백업 예약이 없습니다" 알림과 탐색의
// 경고 세모도 함께 본다.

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

  // 백업이 하나도 없고 켜진 예약도 없다. 알림과 탐색의 경고 세모가 함께 선다.
  await expect(page.getByText("아직 백업이 없습니다.")).toBeVisible();
  await expect(page.getByText("켜진 백업 예약이 없습니다")).toBeVisible();
  const nav = page.getByRole("navigation", { name: "관리자 페이지" });
  await expect(nav.getByRole("link", { name: "백업, 확인 필요" })).toBeVisible();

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
