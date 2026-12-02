import { describe, expect, test } from "vitest";
import { describeSchedule } from "./schedule";

describe("일정 표현식을 사람의 말로 바꾼다", () => {
  test("일정이 없으면 null 이다", () => {
    expect(describeSchedule(null)).toBeNull();
  });

  test.each([
    ["0 2 * * *", "매일 02:00", "매일 02:00에"],
    ["0 0 * * *", "매일 00:00", "매일 00:00에"],
    ["0 23 * * *", "매일 23:00", "매일 23:00에"],
    ["0 3 * * 1", "매주 월요일 03:00", "매주 월요일 03:00에"],
    ["0 18 * * 0", "매주 일요일 18:00", "매주 일요일 18:00에"],
    ["*/30 * * * *", "30분마다", "30분마다"],
    ["*/5 * * * *", "5분마다", "5분마다"],
    ["0 */6 * * *", "6시간마다", "6시간마다"],
    ["0 */1 * * *", "1시간마다", "1시간마다"],
  ])("%s 는 틀의 말이다", (expression, text, phrase) => {
    expect(describeSchedule(expression)).toEqual({ text, phrase, raw: false });
  });

  test.each([
    // 앞의 0 을 뗀 꼴만 틀이다.
    "0 02 * * *",
    "00 2 * * *",
    // 분이 0 이 아니면 정시가 아니다.
    "30 2 * * *",
    "0 * * * *",
    // 요일 범위와 목록은 틀에 없다.
    "0 2 * * 1-5",
    "0 2 * * 1,3",
    "0 2 * * 7",
    // 목록에 없는 간격과 시각.
    "*/40 * * * *",
    "0 */5 * * *",
    "0 24 * * *",
    // 일이나 월을 정한 표현식.
    "0 2 1 * *",
    "0 2 * 1 *",
    // 칸 수가 다섯이 아니다.
    "0 2 * *",
    "",
  ])("%j 는 표현식 그대로 보인다", (expression) => {
    expect(describeSchedule(expression)).toEqual({
      text: expression,
      phrase: expression,
      raw: true,
    });
  });
});
