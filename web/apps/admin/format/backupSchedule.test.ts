// 백업 예약 화면의 글자(티켓 14). 일정의 풀이, 다섯 칸이 아닌 표현식의 안내, 이름과 보관 개수의 규칙을 본다.

import { describe, expect, test } from "vitest";
import { backupScheduleWords, fieldCountMessage, nameProblem, retentionOf } from "./backupSchedule";

describe("일정의 풀이", () => {
  test.each([
    ["0 2 * * *", "매일 02:00", "매일 02:00에 백업합니다."],
    ["0 3 * * 0", "매주 일요일 03:00", "매주 일요일 03:00에 백업합니다."],
    ["0 */6 * * *", "6시간마다", "6시간마다 백업합니다."],
    ["*/30 * * * *", "30분마다", "30분마다 백업합니다."],
    ["0 4 1 * *", "매달 1일 04:00", "매달 1일 04:00에 백업합니다."],
    ["0 23 28 * *", "매달 28일 23:00", "매달 28일 23:00에 백업합니다."],
    // 분이 정각이 아니어도 매일, 매주, 매달 꼴이면 푼다(보드 bk 의 `매주 일요일 03:30`).
    ["30 2 * * *", "매일 02:30", "매일 02:30에 백업합니다."],
    ["30 3 * * 0", "매주 일요일 03:30", "매주 일요일 03:30에 백업합니다."],
    ["15 4 1 * *", "매달 1일 04:15", "매달 1일 04:15에 백업합니다."],
    ["59 0 * * *", "매일 00:59", "매일 00:59에 백업합니다."],
  ])("%s 는 틀의 꼴이라 풀이가 있다", (expression, text, sentence) => {
    expect(backupScheduleWords(expression)).toEqual({ text, sentence, raw: false });
  });

  // 29일에서 31일은 그 날이 없는 달을 cron 이 건너뛰므로 "매달"이라 풀지 않는다.
  test.each([
    "60 3 * * *",
    "0 4 * * 7",
    "0 4 1 3 *",
    "0 4 29 * *",
    "0 4 31 * *",
    "0 4 32 * *",
    "0 24 1 * *",
    "0 4 01 * *",
    "*/7 * * * *",
  ])("%s 는 풀이가 없어 표현식 그대로다", (expression) => {
    expect(backupScheduleWords(expression)).toEqual({
      text: expression,
      sentence: null,
      raw: true,
    });
  });

  test("칸 사이의 공백이 둘이어도 같은 풀이다", () => {
    expect(backupScheduleWords(" 0  2 * *  * ").sentence).toBe("매일 02:00에 백업합니다.");
  });
});

describe("다섯 칸이 아닌 표현식", () => {
  test.each([
    ["0 4 1 *", "다섯 칸이어야 합니다. 지금은 네 칸입니다."],
    ["0", "다섯 칸이어야 합니다. 지금은 한 칸입니다."],
    ["0 4", "다섯 칸이어야 합니다. 지금은 두 칸입니다."],
    ["0 4 1", "다섯 칸이어야 합니다. 지금은 세 칸입니다."],
    ["0 4 1 * * *", "다섯 칸이어야 합니다. 지금은 여섯 칸입니다."],
    ["1 2 3 4 5 6 7 8 9 10", "다섯 칸이어야 합니다. 지금은 열 칸입니다."],
    ["1 2 3 4 5 6 7 8 9 10 11", "다섯 칸이어야 합니다. 지금은 11칸입니다."],
  ])("%s 는 칸 수를 알려 준다", (expression, message) => {
    expect(fieldCountMessage(expression)).toBe(message);
  });

  test("다섯 칸이면 알리지 않는다", () => {
    expect(fieldCountMessage("0 4 1 * *")).toBeNull();
    expect(fieldCountMessage("  0   4 1 * *  ")).toBeNull();
  });

  test("비어 있으면 아직 적지 않은 것이라 알리지 않는다", () => {
    expect(fieldCountMessage("")).toBeNull();
    expect(fieldCountMessage("   ")).toBeNull();
  });
});

describe("예약의 이름", () => {
  test.each(["daily", "weekly-2", "0", "a".repeat(32), "7d"])("%s 는 쓸 수 있다", (name) => {
    expect(nameProblem(name)).toBeNull();
  });

  test.each(["Daily", "-daily", "daily_1", "a".repeat(33), "한글", "a b"])(
    "%s 는 규칙에 맞지 않는다",
    (name) => {
      expect(nameProblem(name)).toBe(
        "규칙에 맞지 않는 이름입니다. 영문 소문자, 숫자, - 로 1~32자이고 영문 소문자나 숫자로 시작해야 합니다.",
      );
    },
  );

  test.each(["now", "command"])("%s 는 손으로 만든 백업의 이름이라 쓰지 못한다", (name) => {
    expect(nameProblem(name)).toBe(
      "now와 command는 예약의 이름으로 쓸 수 없습니다. 지금 백업과 명령이 생성한 백업의 이름에 쓰입니다.",
    );
  });

  test("비어 있으면 규칙에 맞지 않는다", () => {
    expect(nameProblem("")).not.toBeNull();
  });
});

describe("보관 개수", () => {
  test.each([
    ["1", 1],
    ["7", 7],
    [" 12 ", 12],
    ["100", 100],
  ])("%s 는 %i 개다", (text, value) => {
    expect(retentionOf(text)).toBe(value);
  });

  test.each(["", "0", "101", "-1", "1.5", "7개", "1e2", "０７"])("%s 는 쓸 수 없다", (text) => {
    expect(retentionOf(text)).toBeNull();
  });
});
