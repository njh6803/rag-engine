// 일정 표현식을 사람의 말로 바꾼다(admin 명세 "화면"의 일정 고르기 항목). 화면이 틀에서 고른 것을 다섯 칸 표현식으로 바꿔
// 보내므로, 저장된 표현식이 그 꼴 가운데 하나와 글자 그대로 같고 값이 화면의 목록에 있으면 그 틀의 말로 보이고, 아니면 표현식
// 그대로 보인다. 틀린 표현식의 판정은 서버가 한다.
//
//   매일 HH시   `0 H * * *`        매주   `0 H * * D`(0 이 일요일)
//   N분마다     `*/N * * * *`      N시간마다 `0 */N * * *`   숫자는 앞의 0 을 떼고 적는다.

const WEEKDAYS = ["일요일", "월요일", "화요일", "수요일", "목요일", "금요일", "토요일"] as const;
const MINUTE_STEPS: readonly number[] = [5, 10, 15, 20, 30];
const HOUR_STEPS: readonly number[] = [1, 2, 3, 4, 6, 8, 12];

export interface ScheduleText {
  /** 표에 쓰는 글. `매일 02:00`, `6시간마다`, 틀에 없으면 표현식 그대로. */
  readonly text: string;
  /** "서버가 …" 문장에 끼우는 말. 시각을 가리키는 말에는 `에`가 붙고 `마다`에는 붙지 않는다. */
  readonly phrase: string;
  /** 틀에 없는 표현식이라 글자 그대로 보이는가. 고정폭으로 그린다. */
  readonly raw: boolean;
}

/** 앞의 0 이 없는 정수 글자이면 그 값, 아니면 null. */
function plainInteger(text: string | undefined): number | null {
  return text !== undefined && /^(0|[1-9][0-9]*)$/.test(text) ? Number(text) : null;
}

function atTime(hour: number): string {
  return `${String(hour).padStart(2, "0")}:00`;
}

/** 틀에 든 일정이면 그 말이고, 아니면 표현식이다. 일정이 없으면(`null`) null 을 돌려준다. */
export function describeSchedule(expression: string | null): ScheduleText | null {
  if (expression === null) {
    return null;
  }
  const raw: ScheduleText = { text: expression, phrase: expression, raw: true };
  const fields = expression.split(" ");
  if (fields.length !== 5) {
    return raw;
  }
  const [minute, hour, dayOfMonth, month, weekday] = fields;
  if (dayOfMonth !== "*" || month !== "*") {
    return raw;
  }
  const everyMinutes = /^\*\/([0-9]+)$/.exec(minute ?? "");
  if (everyMinutes !== null && hour === "*" && weekday === "*") {
    const step = plainInteger(everyMinutes[1]);
    if (step !== null && MINUTE_STEPS.includes(step)) {
      const text = `${String(step)}분마다`;
      return { text, phrase: text, raw: false };
    }
    return raw;
  }
  if (minute !== "0") {
    return raw;
  }
  const everyHours = /^\*\/([0-9]+)$/.exec(hour ?? "");
  if (everyHours !== null && weekday === "*") {
    const step = plainInteger(everyHours[1]);
    if (step !== null && HOUR_STEPS.includes(step)) {
      const text = `${String(step)}시간마다`;
      return { text, phrase: text, raw: false };
    }
    return raw;
  }
  const at = plainInteger(hour);
  if (at === null || at > 23) {
    return raw;
  }
  if (weekday === "*") {
    const text = `매일 ${atTime(at)}`;
    return { text, phrase: `${text}에`, raw: false };
  }
  const day = plainInteger(weekday);
  const name = day === null ? undefined : WEEKDAYS[day];
  if (name === undefined) {
    return raw;
  }
  const text = `매주 ${name} ${atTime(at)}`;
  return { text, phrase: `${text}에`, raw: false };
}
