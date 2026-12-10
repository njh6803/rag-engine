// 백업 화면의 글자(backup-upgrade 명세 "화면", 그려 둔 보드 bk, bk-failed, bk-running, bk-empty, bk-off, bk-restore, 티켓 13).
// 시각은 서버의 일정 시간대로 `12-07 02:00` 꼴이고, 크기는 1024 단위의 KB, MB, GB 에 숫자 세 자리다. 실패 까닭은 여섯 코드의
// 문장이고, 알림은 상태 경로의 경고 값으로 만든다. 화면이 서버 요청을 모르게 이 파일은 값만 받아 글자를 돌려준다.

import type { BackupRow, BackupStatus, BackupWarning } from "../api/backups";
import { monthDayTimeIn } from "./time";

const UNITS = ["KB", "MB", "GB"] as const;

/**
 * 숫자 세 자리. 10 미만이면 소수 둘째 자리, 100 미만이면 첫째 자리, 그 위는 정수다. 반올림이 자릿수를 넘기면 자릿수를 줄인다.
 * 다음 단위로 올리는 기준은 1000이 아니라 1024라서, KB 와 MB 도 1000에서 1023 사이는 `1000 KB`, `1023 MB` 처럼 네 자리가 된다.
 * 단위는 GB 까지만 세므로(명세가 그 위의 단위를 정하지 않았다) GB 는 999.5부터 `1000 GB`, 1500 GB 는 `1500 GB` 로 네 자리다.
 */
function threeDigits(value: number): string {
  const first = value < 10 ? 2 : value < 100 ? 1 : 0;
  const rounded = Number(value.toFixed(first));
  const places = rounded < 10 ? 2 : rounded < 100 ? 1 : 0;
  return rounded.toFixed(places);
}

/** 바이트를 `2.14 GB` 로 쓴다. 1024 단위로 KB, MB, GB 를 붙이고 GB 가 넘는 값도 GB 로 센다. */
export function backupSize(bytes: number): string {
  let value = bytes / 1024;
  let unit = 0;
  while (unit < UNITS.length - 1 && value >= 1024) {
    value /= 1024;
    unit += 1;
  }
  let text = threeDigits(value);
  // 반올림하면 1024 가 되는 값(1023.99 KB)은 다음 단위로 올려 `1.00 MB` 로 쓴다.
  if (unit < UNITS.length - 1 && Number(text) >= 1024) {
    value /= 1024;
    unit += 1;
    text = threeDigits(value);
  }
  return `${text} ${UNITS[unit] ?? "GB"}`;
}

/** 서버가 준 시각(UTC)을 서버의 일정 시간대 `12-07 02:00` 으로 쓴다. 시각이 없으면 빈 글이다. */
export function backupWhen(iso: string | null, timezone: string): string {
  return iso === null ? "" : monthDayTimeIn(iso, timezone);
}

/** 생성 방법. 예약이면 `daily 예약`, 지금 백업이면 `지금 백업`, 관리 명령이면 `명령` 이다. */
export function backupTrigger(row: Pick<BackupRow, "trigger" | "schedule_name">): string {
  switch (row.trigger) {
    case "schedule":
      return row.schedule_name === null ? "예약" : `${row.schedule_name} 예약`;
    case "now":
      return "지금 백업";
    case "command":
      return "명령";
  }
}

// 실패 까닭의 첫 문장. 마침표는 붙일 때 더한다(자리가 모자란 때는 문장 가운데에 괄호가 들기 때문이다). 여섯 밖의 코드는 까닭을
// 모르는 문장으로 보인다. 대시보드는 필요한 자리와 남은 자리를 싣지 않으므로 이 첫 문장만 쓴다(`backupFailureBase`).
const FAILURE_STEM: Readonly<Record<string, string>> = {
  database_unreachable: "데이터베이스에 연결하지 못했습니다",
  dump_failed: "데이터베이스를 떠내지 못했습니다",
  blob_copy_failed: "원본 파일을 읽지 못했습니다",
  no_space: "백업 볼륨에 남은 자리가 모자랍니다",
  write_failed: "백업 볼륨에 쓰지 못했습니다",
  interrupted: "백업이 끝나기 전에 끊겼습니다",
};
const UNKNOWN_FAILURE_STEM = "백업을 만들지 못했습니다";

function failureStem(code: string | null): string {
  return (code === null ? undefined : FAILURE_STEM[code]) ?? UNKNOWN_FAILURE_STEM;
}

/** 실패 까닭의 첫 문장(괄호 없이). 대시보드의 경고 줄이 쓴다. */
export function backupFailureBase(code: string | null): string {
  return `${failureStem(code)}.`;
}

interface FailureValues {
  readonly code: string | null;
  readonly required_bytes: number | null;
  readonly free_bytes: number | null;
}

/**
 * 실패 까닭의 문장. 자리가 모자란 때는 필요한 자리와 남은 자리를 괄호로 덧붙이고(`(필요 2.20 GB, 남은 자리 1.10 GB)`), 둘 가운데
 * 하나라도 모르면 괄호를 뺀다.
 */
export function backupFailureText(failure: FailureValues): string {
  const stem = failureStem(failure.code);
  if (
    failure.code === "no_space" &&
    failure.required_bytes !== null &&
    failure.free_bytes !== null
  ) {
    return `${stem}(필요 ${backupSize(failure.required_bytes)}, 남은 자리 ${backupSize(failure.free_bytes)}).`;
  }
  return `${stem}.`;
}

/** 목록 위의 요약 한 줄. */
export function backupSummary(list: {
  readonly total_count: number;
  readonly total_bytes: number;
  readonly free_bytes: number;
}): string {
  return `모두 ${String(list.total_count)}개, ${backupSize(list.total_bytes)}. 백업 볼륨이 든 디스크에 남은 자리 ${backupSize(list.free_bytes)}. 최근 것부터 보입니다.`;
}

/** 화면 위 알림의 한 줄. `danger` 는 빨간 알림, `warning` 은 노란 알림이다. */
export interface BackupAlertRow {
  readonly key: string;
  readonly tone: "danger" | "warning";
  readonly title: string;
  readonly body: string;
}

const NO_SPACE_TODO = "오래된 백업을 삭제하거나 볼륨을 늘린 뒤 '지금 백업'으로 확인하세요.";
const OTHER_TODO = "'지금 백업'으로 다시 확인하세요.";
const ALL_OFF =
  "꺼 둔 예약은 백업하지 않습니다. 복원한 뒤라면 복원이 예약을 모두 꺼 두었습니다. 예약과 보관 개수를 본 뒤 켜세요.";
const NO_SCHEDULE =
  "예약을 생성하기 전에는 백업이 저절로 생성되지 않습니다. 예약을 생성하거나 '지금 백업'으로 바로 백업하세요.";
// 예약 목록을 읽지 못해 줄 수를 모를 때만 쓴다. 예약이 없는지 모두 꺼졌는지는 가르지 않는다.
const UNSURE_OFF = "예약이 없거나 모두 꺼져 있어 백업이 저절로 생성되지 않습니다.";

function alertOf(
  warning: BackupWarning,
  index: number,
  timezone: string,
  scheduleCount: number | null,
): BackupAlertRow {
  const key = `${warning.kind}-${String(index)}`;
  const subject = `${backupWhen(warning.at, timezone)}의 ${warning.schedule_name ?? ""} 예약:`;
  switch (warning.kind) {
    case "latest_failed": {
      const todo = warning.code === "no_space" ? NO_SPACE_TODO : OTHER_TODO;
      return {
        key,
        tone: "danger",
        title: "가장 최근 예약 백업이 실패했습니다",
        body: `${subject} ${backupFailureText(warning)} ${todo} 다음 예약 백업이 성공하면 이 알림이 사라집니다.`,
      };
    }
    case "missed": {
      const more =
        warning.more !== null && warning.more > 0
          ? ` 밀린 예약이 ${String(warning.more)}개 더 있습니다.`
          : "";
      return {
        key,
        tone: "danger",
        title: "예약 백업이 제때 생성되지 않았습니다",
        body: `${subject} 백업이 시작되지 않았습니다. 작업자가 떠 있는지 확인하세요.${more}`,
      };
    }
    case "none_enabled":
      return {
        key,
        tone: "warning",
        title: "켜진 백업 예약이 없습니다",
        body: scheduleCount === null ? UNSURE_OFF : scheduleCount === 0 ? NO_SCHEDULE : ALL_OFF,
      };
  }
}

/**
 * 화면 위의 알림들. 서버가 준 차례(마지막 백업 실패, 제때 시작되지 않음, 켜진 예약 없음)를 그대로 따른다. `scheduleCount` 는
 * 예약 목록의 줄 수이고, 켜진 예약이 없을 때 예약이 하나도 없는지 모두 꺼졌는지를 가른다. 읽지 못했으면 null 이다.
 */
export function backupAlerts(
  status: BackupStatus,
  scheduleCount: number | null,
): readonly BackupAlertRow[] {
  return status.warnings.map((warning, index) =>
    alertOf(warning, index, status.timezone, scheduleCount),
  );
}

/** 복원 명령의 `<파일 이름>` 자리. 다 된 백업이 없으면 이 글이 그대로 보인다. */
export const RESTORE_PLACEHOLDER = "<파일 이름>";

/** 목록에서 가장 최근에 다 된 백업의 이름. 목록은 최근 것부터이므로 앞에서 처음 만나는 다 된 백업이다. 없으면 null 이다. */
export function latestCompleteName(rows: readonly BackupRow[]): string | null {
  return rows.find((row) => row.status === "complete" && row.name !== null)?.name ?? null;
}

/** 복원 칸의 명령들. 꺼내기, 멈추기, 복원, 띄우기의 차례와, 파일이 새었을 때 바꾸는 서명 키의 명령이다. */
export interface RestoreCommands {
  readonly eject: string;
  readonly stop: string;
  readonly restore: string;
  readonly start: string;
  readonly rotate: string;
}

export function restoreCommands(fileName: string | null): RestoreCommands {
  const name = fileName ?? RESTORE_PLACEHOLDER;
  return {
    eject: `docker compose cp server:/backups/${name} ./`,
    stop: "docker compose stop server worker admin",
    restore: `docker compose run --rm --no-deps server rag-engine backup restore ${name}`,
    start: "docker compose up -d --wait",
    rotate: "docker compose exec server rag-engine rotate-signing-key",
  };
}
