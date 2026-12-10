// 백업 화면의 글자(backup-upgrade 명세 "화면", 티켓 13). 크기는 1024 단위의 세 자리 숫자, 시각은 서버의 일정 시간대, 실패 까닭은
// 여섯 코드의 문장이다. 값은 그려 둔 보드(bk)의 글에서 가져왔다.

import { describe, expect, test } from "vitest";
import type { BackupRow } from "../api/backups";
import { aBackupWarning } from "../testing/dashboard";
import {
  backupAlerts,
  backupFailureText,
  backupSize,
  backupSummary,
  backupTrigger,
  backupWhen,
  latestCompleteName,
  RESTORE_PLACEHOLDER,
  restoreCommands,
} from "./backups";

const KB = 1024;
const MB = KB * 1024;
const GB = MB * 1024;

function aRow(overrides: Partial<BackupRow> = {}): BackupRow {
  return {
    name: "rag-engine-20261207T011200Z-now.backup",
    status: "complete",
    started_at: "2026-12-07T01:12:00Z",
    trigger: "now",
    schedule_name: null,
    size_bytes: 2.14 * GB,
    failure: null,
    ...overrides,
  };
}

describe("크기", () => {
  test.each([
    [2.14 * GB, "2.14 GB"],
    [2.1 * GB, "2.10 GB"],
    [44.2 * GB, "44.2 GB"],
    [112 * GB, "112 GB"],
    [2.2 * GB, "2.20 GB"],
    [1.1 * GB, "1.10 GB"],
  ])("보드의 값 %d 바이트는 %s 이다", (bytes, text) => {
    expect(backupSize(bytes)).toBe(text);
  });

  test("1024 단위로 KB, MB, GB 를 붙이고 숫자는 세 자리다", () => {
    expect(backupSize(0)).toBe("0.00 KB");
    expect(backupSize(512 * KB)).toBe("512 KB");
    expect(backupSize(1.5 * MB)).toBe("1.50 MB");
    // GB 위의 단위는 없어서 1 TB 가 넘는 값은 GB 로 센다(네 자리가 된다).
    expect(backupSize(1500 * 1024 * MB)).toBe("1500 GB");
    expect(backupSize(25.04 * MB)).toBe("25.0 MB");
    expect(backupSize(999 * GB)).toBe("999 GB");
    // 올림 기준은 1024 라서 1000에서 1023 사이는 KB 와 MB 에서도 네 자리다.
    expect(backupSize(1000 * 1024)).toBe("1000 KB");
    expect(backupSize(1023 * MB)).toBe("1023 MB");
  });

  test("반올림이 자릿수를 넘기면 자릿수를 줄이고, 단위를 넘기면 단위를 올린다", () => {
    expect(backupSize(9.996 * MB)).toBe("10.0 MB");
    expect(backupSize(99.96 * MB)).toBe("100 MB");
    expect(backupSize(MB - 1)).toBe("1.00 MB");
  });

  test("GB 가 넘는 큰 값은 GB 로 센다", () => {
    expect(backupSize(1500 * GB)).toBe("1500 GB");
  });
});

describe("시각", () => {
  test("서버의 일정 시간대로 12-07 02:00 꼴로 쓴다", () => {
    expect(backupWhen("2026-12-06T17:00:00Z", "Asia/Seoul")).toBe("12-07 02:00");
    expect(backupWhen("2026-12-06T17:00:00Z", "UTC")).toBe("12-06 17:00");
  });

  test("시각이 없으면 비운다", () => {
    expect(backupWhen(null, "Asia/Seoul")).toBe("");
  });
});

describe("생성 방법", () => {
  test("예약은 이름 예약, 지금 백업과 명령은 그 이름이다", () => {
    expect(backupTrigger(aRow({ trigger: "schedule", schedule_name: "daily" }))).toBe("daily 예약");
    expect(backupTrigger(aRow({ trigger: "now" }))).toBe("지금 백업");
    expect(backupTrigger(aRow({ trigger: "command" }))).toBe("명령");
  });

  test("지워진 예약이 만든 백업도 예약의 이름이 남아 있으면 이름 예약이다", () => {
    expect(backupTrigger(aRow({ trigger: "schedule", schedule_name: "gone" }))).toBe("gone 예약");
  });
});

describe("실패 까닭", () => {
  test.each([
    ["database_unreachable", "데이터베이스에 연결하지 못했습니다."],
    ["dump_failed", "데이터베이스를 떠내지 못했습니다."],
    ["blob_copy_failed", "원본 파일을 읽지 못했습니다."],
    ["write_failed", "백업 볼륨에 쓰지 못했습니다."],
    ["interrupted", "백업이 끝나기 전에 끊겼습니다."],
  ] as const)("%s 는 한 문장이다", (code, text) => {
    expect(backupFailureText({ code, required_bytes: null, free_bytes: null })).toBe(text);
  });

  test("자리가 모자란 때는 필요한 자리와 남은 자리를 괄호로 덧붙인다", () => {
    expect(
      backupFailureText({ code: "no_space", required_bytes: 2.2 * GB, free_bytes: 1.1 * GB }),
    ).toBe("백업 볼륨에 남은 자리가 모자랍니다(필요 2.20 GB, 남은 자리 1.10 GB).");
  });

  test("두 값 가운데 하나라도 모르면 괄호를 뺀다", () => {
    const bare = "백업 볼륨에 남은 자리가 모자랍니다.";
    expect(backupFailureText({ code: "no_space", required_bytes: null, free_bytes: null })).toBe(
      bare,
    );
    expect(backupFailureText({ code: "no_space", required_bytes: GB, free_bytes: null })).toBe(
      bare,
    );
    expect(backupFailureText({ code: "no_space", required_bytes: null, free_bytes: GB })).toBe(
      bare,
    );
  });

  test("여섯 밖의 코드는 까닭을 모르는 문장이다", () => {
    expect(
      backupFailureText({ code: "internal_error", required_bytes: null, free_bytes: null }),
    ).toBe("백업을 만들지 못했습니다.");
  });
});

describe("목록 위의 요약", () => {
  test("개수와 쓴 자리와 남은 자리를 적는다", () => {
    expect(backupSummary({ total_count: 21, total_bytes: 44.2 * GB, free_bytes: 112 * GB })).toBe(
      "모두 21개, 44.2 GB. 백업 볼륨이 든 디스크에 남은 자리 112 GB. 최근 것부터 보입니다.",
    );
  });
});

describe("알림", () => {
  const status = (warnings: ReturnType<typeof aBackupWarning>[]) => ({
    warnings,
    timezone: "Asia/Seoul",
  });

  test("경고가 없으면 알림도 없다", () => {
    expect(backupAlerts(status([]), 2)).toEqual([]);
  });

  test("마지막 백업 실패는 시각과 이름과 까닭과 할 일을 한 줄로 알린다", () => {
    const [alert] = backupAlerts(
      status([
        aBackupWarning({
          kind: "latest_failed",
          schedule_name: "daily",
          at: "2026-12-06T17:00:00Z",
          code: "no_space",
          required_bytes: 2.2 * GB,
          free_bytes: 1.1 * GB,
        }),
      ]),
      2,
    );

    expect(alert?.tone).toBe("danger");
    expect(alert?.title).toBe("가장 최근 예약 백업이 실패했습니다");
    expect(alert?.body).toBe(
      "12-07 02:00의 daily 예약: 백업 볼륨에 남은 자리가 모자랍니다(필요 2.20 GB, 남은 자리 1.10 GB). 오래된 백업을 삭제하거나 볼륨을 늘린 뒤 '지금 백업'으로 확인하세요. 다음 예약 백업이 성공하면 이 알림이 사라집니다.",
    );
  });

  test("자리 말고 다른 까닭이면 할 일이 다시 확인하라는 말이다", () => {
    const [alert] = backupAlerts(
      status([aBackupWarning({ kind: "latest_failed", code: "dump_failed" })]),
      2,
    );

    expect(alert?.body).toBe(
      "12-07 02:00의 daily 예약: 데이터베이스를 떠내지 못했습니다. '지금 백업'으로 다시 확인하세요. 다음 예약 백업이 성공하면 이 알림이 사라집니다.",
    );
  });

  test("밀린 예약은 작업자를 확인하라고 하고 더 밀린 예약의 수를 잇는다", () => {
    const warning = aBackupWarning({
      kind: "missed",
      code: null,
      at: "2026-12-06T17:00:00Z",
    });
    const [alone] = backupAlerts(status([{ ...warning, more: null }]), 2);
    const [more] = backupAlerts(status([{ ...warning, more: 2 }]), 2);

    expect(alone?.tone).toBe("danger");
    expect(alone?.title).toBe("예약 백업이 제때 생성되지 않았습니다");
    expect(alone?.body).toBe(
      "12-07 02:00의 daily 예약: 백업이 시작되지 않았습니다. 작업자가 떠 있는지 확인하세요.",
    );
    expect(more?.body).toBe(
      "12-07 02:00의 daily 예약: 백업이 시작되지 않았습니다. 작업자가 떠 있는지 확인하세요. 밀린 예약이 2개 더 있습니다.",
    );
  });

  test("켜진 예약이 없을 때 예약이 모두 꺼져 있으면 복원 뒤의 일을 알린다", () => {
    const none = aBackupWarning({
      kind: "none_enabled",
      schedule_name: null,
      at: null,
      code: null,
    });

    const [alert] = backupAlerts(status([none]), 2);

    expect(alert?.tone).toBe("warning");
    expect(alert?.title).toBe("켜진 백업 예약이 없습니다");
    expect(alert?.body).toBe(
      "꺼 둔 예약은 백업하지 않습니다. 복원한 뒤라면 복원이 예약을 모두 꺼 두었습니다. 예약과 보관 개수를 본 뒤 켜세요.",
    );
  });

  test("켜진 예약이 없을 때 예약이 하나도 없으면 예약을 만들라고 알린다", () => {
    const none = aBackupWarning({
      kind: "none_enabled",
      schedule_name: null,
      at: null,
      code: null,
    });

    const [alert] = backupAlerts(status([none]), 0);

    expect(alert?.body).toBe(
      "예약을 생성하기 전에는 백업이 저절로 생성되지 않습니다. 예약을 생성하거나 '지금 백업'으로 바로 백업하세요.",
    );
  });

  test("예약 목록을 아직 못 읽었으면 둘을 가르지 않는 문장을 쓴다", () => {
    const none = aBackupWarning({
      kind: "none_enabled",
      schedule_name: null,
      at: null,
      code: null,
    });

    const [alert] = backupAlerts(status([none]), null);

    expect(alert?.body).toBe("예약이 없거나 모두 꺼져 있어 백업이 저절로 생성되지 않습니다.");
  });

  test("서버가 준 차례를 그대로 따르고 줄마다 다른 열쇠를 갖는다", () => {
    const alerts = backupAlerts(
      status([
        aBackupWarning({ kind: "latest_failed" }),
        aBackupWarning({ kind: "missed", code: null }),
        aBackupWarning({ kind: "none_enabled", schedule_name: null, at: null, code: null }),
      ]),
      0,
    );

    expect(alerts.map((alert) => alert.title)).toEqual([
      "가장 최근 예약 백업이 실패했습니다",
      "예약 백업이 제때 생성되지 않았습니다",
      "켜진 백업 예약이 없습니다",
    ]);
    expect(new Set(alerts.map((alert) => alert.key)).size).toBe(3);
  });
});

describe("복원 명령", () => {
  test("가장 최근 다 된 백업의 이름을 넣는다", () => {
    const rows = [
      aRow({ name: null, status: "running", started_at: null }),
      aRow({ name: "rag-engine-20261207T011200Z-running.backup", status: "running" }),
      aRow({ name: "rag-engine-20261207T010000Z-failed.backup", status: "failed" }),
      aRow({ name: "rag-engine-20261206T170000Z-daily.backup" }),
      aRow({ name: "rag-engine-20261205T170000Z-daily.backup" }),
    ];

    expect(latestCompleteName(rows)).toBe("rag-engine-20261206T170000Z-daily.backup");
  });

  test("다 된 백업이 없으면 이름이 없다", () => {
    expect(latestCompleteName([])).toBeNull();
    expect(latestCompleteName([aRow({ status: "failed" })])).toBeNull();
  });

  test("명령의 차례는 꺼내기, 멈추기, 복원, 띄우기이고 서명 키 바꾸기가 따로 있다", () => {
    const commands = restoreCommands("rag-engine-20261206T170000Z-daily.backup");

    expect(commands.eject).toBe(
      "docker compose cp server:/backups/rag-engine-20261206T170000Z-daily.backup ./",
    );
    expect(commands.stop).toBe("docker compose stop server worker admin");
    expect(commands.restore).toBe(
      "docker compose run --rm --no-deps server rag-engine backup restore rag-engine-20261206T170000Z-daily.backup",
    );
    expect(commands.start).toBe("docker compose up -d --wait");
    expect(commands.rotate).toBe("docker compose exec server rag-engine rotate-signing-key");
  });

  test("이름이 없으면 파일 이름 자리표시가 그대로 보인다", () => {
    const commands = restoreCommands(null);

    expect(RESTORE_PLACEHOLDER).toBe("<파일 이름>");
    expect(commands.eject).toBe("docker compose cp server:/backups/<파일 이름> ./");
    expect(commands.restore).toBe(
      "docker compose run --rm --no-deps server rag-engine backup restore <파일 이름>",
    );
  });
});
