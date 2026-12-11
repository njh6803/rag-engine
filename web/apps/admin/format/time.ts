// 시각과 시간의 글자(admin 명세 "화면", 그려 둔 보드). 시각은 화면 시간대로 `11-26 17:36` 꼴이고, 걸린 시간은 `3분 10초`
// 꼴이다.

function two(value: number): string {
  return String(value).padStart(2, "0");
}

/** 서버가 준 시각(UTC `Z`)을 화면 시간대의 `11-26 17:36` 으로 쓴다. */
export function monthDayTime(iso: string): string {
  const at = new Date(iso);
  return `${two(at.getMonth() + 1)}-${two(at.getDate())} ${two(at.getHours())}:${two(at.getMinutes())}`;
}

/**
 * 서버가 준 시각을 `timeZone`(서버의 일정 시간대 이름)의 `12-07 02:00` 으로 쓴다. 예약한 때를 가리키는 말이라 브라우저의
 * 시간대가 아니라 서버의 일정 시간대로 적는다(backup-upgrade 명세 "화면"). 시간대 이름을 이 브라우저가 모르면 화면 시간대로
 * 쓴다.
 */
export function monthDayTimeIn(iso: string, timeZone: string): string {
  const parts = zonedParts(iso, timeZone);
  const month = parts?.get("month");
  const day = parts?.get("day");
  const hour = parts?.get("hour");
  const minute = parts?.get("minute");
  if (month === undefined || day === undefined || hour === undefined || minute === undefined) {
    return monthDayTime(iso);
  }
  return `${month}-${day} ${hour}:${minute}`;
}

function zonedParts(iso: string, timeZone: string): ReadonlyMap<string, string> | null {
  try {
    const formatter = new Intl.DateTimeFormat("en-US", {
      timeZone,
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    });
    return new Map(formatter.formatToParts(new Date(iso)).map((part) => [part.type, part.value]));
  } catch {
    return null;
  }
}

/** 서버가 준 시각을 화면 시간대의 `2026-11-26 17:36` 으로 쓴다. 연도가 필요한 만료, 발급, 계정을 만든 시각에 쓴다. */
export function fullTime(iso: string): string {
  return `${String(new Date(iso).getFullYear())}-${monthDayTime(iso)}`;
}

/** 서버가 준 시각을 화면 시간대의 `19:26` 으로 쓴다. */
export function clock(iso: string): string {
  const at = new Date(iso);
  return `${two(at.getHours())}:${two(at.getMinutes())}`;
}

/** 걸린 시간. 1분 미만은 `38초`, 1시간 미만은 `3분 10초`, 그 뒤는 `1시간 05분` 이다. */
export function duration(milliseconds: number): string {
  const seconds = Math.max(0, Math.floor(milliseconds / 1000));
  if (seconds < 60) {
    return `${String(seconds)}초`;
  }
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) {
    return `${String(minutes)}분 ${two(seconds % 60)}초`;
  }
  return `${String(Math.floor(minutes / 60))}시간 ${two(minutes % 60)}분`;
}

/** 지금까지 지난 시간. 돌고 있는 일에 쓴다. 1분 미만은 `38초째`, 한 시간 미만은 `12분째`, 그 뒤는 `1시간 05분째` 다. */
export function elapsed(milliseconds: number): string {
  const seconds = Math.max(0, Math.floor(milliseconds / 1000));
  if (seconds < 60) {
    return `${String(seconds)}초째`;
  }
  const minutes = Math.floor(seconds / 60);
  return minutes < 60
    ? `${String(minutes)}분째`
    : `${String(Math.floor(minutes / 60))}시간 ${two(minutes % 60)}분째`;
}

/** 1,104 처럼 천 단위로 끊는다. */
export function count(value: number): string {
  return value.toLocaleString("en-US");
}
