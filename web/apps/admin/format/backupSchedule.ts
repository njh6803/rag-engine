// 백업 예약 화면의 글자(backup-upgrade 명세 "백업 예약", "화면", 그려 둔 보드 bk, bk-create, bk-edit, 부품 cmp-schedule, 티켓 14).
// 일정의 풀이는 "에 백업합니다."를 붙인 꼴이고, 그림의 네 꼴(매일, 매주, 정해 둔 간격, 매달 며칠)만 푼다. 매일·매주·매달은
// 분까지 정해진 때를 이 파일이 풀고, 간격은 원천의 일정 풀이(`format/schedule.ts`)를 쓴다. 그 밖의 표현식은 풀이가 없다. 다섯 칸이 아닌 표현식은 서버에 묻기 전에 칸 수를 알리고, 이름과 보관 개수는
// 서버와 같은 규칙으로 먼저 본다(서버가 다시 본다). 이 파일은 값만 받아 글자를 돌려주고 서버 요청을 모른다.

import { describeSchedule, plainInteger, WEEKDAY_CHOICES } from "./schedule";

export interface ScheduleWords {
  /** 표에 쓰는 풀이. `매일 02:00`. 풀이가 없으면 표현식 그대로다. */
  readonly text: string;
  /** 일정 고르기 아래의 풀이 한 줄(`매일 02:00에 백업합니다.`). 풀이가 없으면 null 이다. */
  readonly sentence: string | null;
  /** 풀이가 없어 표현식 그대로 보인다(고정폭으로 그린다). */
  readonly raw: boolean;
}

/** 칸 사이의 공백을 하나로 줄인다. 서버가 저장한 표현식은 이미 그 꼴이고, 칸에 직접 쓴 글은 공백이 여럿일 수 있다. */
function normalized(expression: string): string {
  return expression.trim().split(/\s+/).join(" ");
}

/**
 * "매달"이라고 풀어 말해도 거짓이 되지 않는 마지막 날. cron 은 29일에서 31일이 없는 달을 건너뛰므로 그 날들은 풀지 않고
 * 표현식 그대로 둔다.
 */
const MONTHLY_LAST_DAY = 28;

/** 시와 분이 정해진 때(`HH:MM`)면 그 글이고, 분이나 시가 정수가 아니거나 범위 밖이면 null 이다. */
function clockText(minuteText: string | undefined, hourText: string | undefined): string | null {
  const minute = plainInteger(minuteText);
  const hour = plainInteger(hourText);
  if (minute === null || minute > 59 || hour === null || hour > 23) {
    return null;
  }
  return `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;
}

/**
 * 분과 시가 정해진 매일(`30 2 * * *`), 매주(`30 3 * * 0`), 매달(`0 4 1 * *`, 1일에서 28일)의 풀이이고, 그 꼴이 아니면 null 이다.
 * 원천의 풀이는 정각만 풀지만 백업은 분까지 정해 쓰는 일이 많아 분도 푼다(보드 bk 의 `매주 일요일 03:30`).
 */
function fixedTimeWords(expression: string): string | null {
  const [minuteText, hourText, dayText, month, weekdayText, ...rest] = expression.split(" ");
  if (month !== "*" || rest.length > 0) {
    return null;
  }
  const time = clockText(minuteText, hourText);
  if (time === null) {
    return null;
  }
  if (dayText === "*" && weekdayText === "*") {
    return `매일 ${time}`;
  }
  if (dayText === "*") {
    const weekday = plainInteger(weekdayText);
    const name = WEEKDAY_CHOICES.find((choice) => choice.value === weekday)?.label;
    return name === undefined ? null : `매주 ${name} ${time}`;
  }
  const day = plainInteger(dayText);
  if (weekdayText === "*" && day !== null && day >= 1 && day <= MONTHLY_LAST_DAY) {
    return `매달 ${String(day)}일 ${time}`;
  }
  return null;
}

/** 일정의 말. `verb` 는 그 일정이 되풀이하는 일이다("백업합니다", "평가합니다"). */
export function scheduleWords(expression: string, verb: string): ScheduleWords {
  const flat = normalized(expression);
  const fixed = fixedTimeWords(flat);
  if (fixed !== null) {
    return { text: fixed, sentence: `${fixed}에 ${verb}.`, raw: false };
  }
  const described = describeSchedule(flat);
  if (described === null || described.raw) {
    return { text: flat, sentence: null, raw: true };
  }
  return { text: described.text, sentence: `${described.phrase} ${verb}.`, raw: false };
}

export function backupScheduleWords(expression: string): ScheduleWords {
  return scheduleWords(expression, "백업합니다");
}

// 칸 수를 말로 쓴다. 열을 넘으면 숫자로 쓴다.
const COUNT_WORD: ReadonlyMap<number, string> = new Map([
  [1, "한"],
  [2, "두"],
  [3, "세"],
  [4, "네"],
  [6, "여섯"],
  [7, "일곱"],
  [8, "여덟"],
  [9, "아홉"],
  [10, "열"],
]);

/**
 * 다섯 칸이 아니면 칸 수를 알리는 글이고, 다섯 칸이거나 아직 아무것도 적지 않았으면 null 이다. 이 글이 있으면 서버에 묻지
 * 않는다(명세 "화면").
 */
export function fieldCountMessage(expression: string): string | null {
  const flat = normalized(expression);
  if (flat === "") {
    return null;
  }
  const count = flat.split(" ").length;
  if (count === 5) {
    return null;
  }
  const word = COUNT_WORD.get(count);
  return `다섯 칸이어야 합니다. 지금은 ${word === undefined ? String(count) : `${word} `}칸입니다.`;
}

/** 직접 쓰기 칸이 비었을 때. 서버에 보내기 전에 알린다. */
export const SCHEDULE_EMPTY = "일정을 적으세요. 분, 시, 일, 월, 요일 다섯 칸을 띄어 씁니다.";

const NAME_RULE = /^[a-z0-9][a-z0-9-]{0,31}$/;

/** 이름 칸의 도움말(보드 bk-create). */
export const NAME_HELP =
  "영문 소문자, 숫자, - 로 짓습니다. 백업 목록의 생성 방법과 파일 이름에 쓰입니다.";
export const NAME_INVALID =
  "규칙에 맞지 않는 이름입니다. 영문 소문자, 숫자, - 로 1~32자이고 영문 소문자나 숫자로 시작해야 합니다.";
export const NAME_RESERVED =
  "now와 command는 예약의 이름으로 쓸 수 없습니다. 지금 백업과 명령이 생성한 백업의 이름에 쓰입니다.";

/** 이름이 규칙에 맞지 않으면 그 까닭의 글이고, 쓸 수 있으면 null 이다. */
export function nameProblem(name: string): string | null {
  if (!NAME_RULE.test(name)) {
    return NAME_INVALID;
  }
  return name === "now" || name === "command" ? NAME_RESERVED : null;
}

export const RETENTION_INVALID = "보관 개수는 1에서 100 사이의 정수입니다.";

/** 보관 개수 칸의 글을 1에서 100 사이의 정수로 읽는다. 쓸 수 없으면 null 이다. */
export function retentionOf(text: string): number | null {
  const trimmed = text.trim();
  if (!/^[0-9]+$/.test(trimmed)) {
    return null;
  }
  const value = Number(trimmed);
  return value >= 1 && value <= 100 ? value : null;
}
