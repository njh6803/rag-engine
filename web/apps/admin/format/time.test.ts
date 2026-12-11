import { describe, expect, test } from "vitest";
import { clock, count, duration, elapsed, fullTime, monthDayTime, monthDayTimeIn } from "./time";

/** 화면 시간대의 시각을 서버가 주는 꼴(UTC `Z`)로 쓴다. 시험이 어느 시간대에서 돌아도 같은 글자가 나온다. */
function isoAt(month: number, day: number, hour: number, minute: number): string {
  return new Date(2026, month - 1, day, hour, minute, 30).toISOString();
}

describe("시각", () => {
  test("월-일 시:분으로 쓰고 한 자리 수는 0 으로 채운다", () => {
    expect(monthDayTime(isoAt(11, 26, 17, 36))).toBe("11-26 17:36");
    expect(monthDayTime(isoAt(1, 3, 2, 5))).toBe("01-03 02:05");
  });

  test("연-월-일 시:분으로 쓰면 연도가 앞에 붙는다", () => {
    expect(fullTime(isoAt(11, 6, 13, 20))).toBe("2026-11-06 13:20");
    expect(fullTime(isoAt(1, 3, 2, 5))).toBe("2026-01-03 02:05");
  });

  test("시:분만 쓸 수도 있다", () => {
    expect(clock(isoAt(11, 26, 19, 26))).toBe("19:26");
  });
});

describe("서버의 일정 시간대로 쓰는 시각", () => {
  test("브라우저가 아니라 넘긴 시간대의 월-일 시:분으로 쓴다", () => {
    expect(monthDayTimeIn("2026-12-06T17:00:00Z", "Asia/Seoul")).toBe("12-07 02:00");
    expect(monthDayTimeIn("2026-12-06T17:00:00Z", "UTC")).toBe("12-06 17:00");
  });

  test("자정 직후도 24시가 아니라 00시로 쓴다", () => {
    expect(monthDayTimeIn("2026-12-06T15:05:00Z", "Asia/Seoul")).toBe("12-07 00:05");
  });

  test("브라우저가 모르는 시간대 이름이면 화면 시간대로 쓴다", () => {
    const iso = "2026-12-06T17:00:00Z";
    expect(monthDayTimeIn(iso, "Not/AZone")).toBe(monthDayTime(iso));
  });
});

describe("걸린 시간", () => {
  test.each([
    [2_000, "2초"],
    [38_000, "38초"],
    [62_000, "1분 02초"],
    [190_000, "3분 10초"],
    [2_475_000, "41분 15초"],
    [3_900_000, "1시간 05분"],
  ])("%i 밀리초는 %s 이다", (milliseconds, expected) => {
    expect(duration(milliseconds)).toBe(expected);
  });

  test("음수는 0초로 본다", () => {
    expect(duration(-5_000)).toBe("0초");
  });
});

describe("지금까지 지난 시간", () => {
  test.each([
    [38_000, "38초째"],
    [12 * 60_000 + 20_000, "12분째"],
    [65 * 60_000, "1시간 05분째"],
  ])("%i 밀리초는 %s 이다", (milliseconds, expected) => {
    expect(elapsed(milliseconds)).toBe(expected);
  });
});

test("숫자는 천 단위로 끊는다", () => {
  expect(count(1104)).toBe("1,104");
  expect(count(8)).toBe("8");
});
