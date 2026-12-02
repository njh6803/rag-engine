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

/** 서버가 준 시각을 화면 시간대의 `2026-11-26 17:36` 으로 쓴다. 해를 넘겨 남는 시각(계정을 만든 때)에 쓴다. */
export function dateTime(iso: string): string {
  const at = new Date(iso);
  return `${String(at.getFullYear())}-${monthDayTime(iso)}`;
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
