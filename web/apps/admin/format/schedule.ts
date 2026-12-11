// 일정 표현식과 화면의 일정 틀을 오간다(admin 명세 "화면"의 일정 고르기 항목). 화면이 틀에서 고른 것을 다섯 칸 표현식으로 바꿔
// 보내고, 저장된 표현식이 그 꼴 가운데 하나와 글자 그대로 같고 값이 화면의 목록에 있으면 그 틀로, 아니면 "직접 쓰기"로 보인다.
// 틀린 표현식의 판정은 서버가 한다.
//
//   매일 HH시   `0 H * * *`        매주   `0 H * * D`(0 이 일요일)
//   N분마다     `*/N * * * *`      N시간마다 `0 */N * * *`   숫자는 앞의 0 을 떼고 적는다.

/** 요일의 값(0 이 일요일)과 보이는 말. 월요일부터 일요일까지 보인다. */
export const WEEKDAY_CHOICES: readonly { readonly value: number; readonly label: string }[] = [
  { value: 1, label: "월요일" },
  { value: 2, label: "화요일" },
  { value: 3, label: "수요일" },
  { value: 4, label: "목요일" },
  { value: 5, label: "금요일" },
  { value: 6, label: "토요일" },
  { value: 0, label: "일요일" },
];

/** 시각의 목록. 정시 스물넷이다. */
export const HOUR_CHOICES: readonly { readonly value: number; readonly label: string }[] =
  Array.from({ length: 24 }, (_, value) => ({ value, label: atTime(value) }));

export interface IntervalChoice {
  readonly unit: "minutes" | "hours";
  readonly step: number;
}

/** 간격의 목록. 한 시간이나 하루를 똑같이 나누는 값만 둔다. */
export const INTERVAL_CHOICES: readonly IntervalChoice[] = [
  ...[5, 10, 15, 20, 30].map((step): IntervalChoice => ({ unit: "minutes", step })),
  ...[1, 2, 3, 4, 6, 8, 12].map((step): IntervalChoice => ({ unit: "hours", step })),
];

/** 간격 하나의 말. `30분`, `6시간`이다. */
export function intervalLabel(interval: IntervalChoice): string {
  return `${String(interval.step)}${interval.unit === "minutes" ? "분" : "시간"}`;
}

export interface ScheduleText {
  /** 표에 쓰는 글. `매일 02:00`, `6시간마다`, 틀에 없으면 표현식 그대로. */
  readonly text: string;
  /** "서버가 …" 문장에 끼우는 말. 시각을 가리키는 말에는 `에`가 붙고 `마다`에는 붙지 않는다. */
  readonly phrase: string;
  /** 틀에 없는 표현식이라 글자 그대로 보이는가. 고정폭으로 그린다. */
  readonly raw: boolean;
}

/** 일정을 고르는 칸의 상태. 틀마다 고른 값을 들고 있어, 틀을 바꿨다 돌아와도 앞에 고른 값이 남는다. */
export interface ScheduleDraft {
  readonly kind: "daily" | "weekly" | "interval" | "cron" | "none";
  readonly dailyHour: number;
  /** 요일의 값. 0 이 일요일이다. */
  readonly weekday: number;
  readonly weeklyHour: number;
  readonly interval: IntervalChoice;
  /** 직접 쓴 표현식. */
  readonly cron: string;
}

/** 표현식이 틀에서 나온 꼴일 때 그 틀과 값. */
type Template =
  | { readonly kind: "daily"; readonly hour: number }
  | { readonly kind: "weekly"; readonly weekday: number; readonly hour: number }
  | { readonly kind: "interval"; readonly interval: IntervalChoice };

/** 앞의 0 이 없는 정수 글자이면 그 값, 아니면 null. */
export function plainInteger(text: string | undefined): number | null {
  return text !== undefined && /^(0|[1-9][0-9]*)$/.test(text) ? Number(text) : null;
}

function atTime(hour: number): string {
  return `${String(hour).padStart(2, "0")}:00`;
}

function stepOf(field: string | undefined, allowed: readonly IntervalChoice[]): number | null {
  const match = /^\*\/([0-9]+)$/.exec(field ?? "");
  const step = plainInteger(match?.[1]);
  return step !== null && allowed.some((choice) => choice.step === step) ? step : null;
}

/** 표현식이 틀의 꼴이고 값이 화면의 목록에 있으면 그 틀이고, 아니면 null 이다. */
function templateOf(expression: string): Template | null {
  const fields = expression.split(" ");
  if (fields.length !== 5) {
    return null;
  }
  const [minute, hour, dayOfMonth, month, weekday] = fields;
  if (dayOfMonth !== "*" || month !== "*") {
    return null;
  }
  if (hour === "*" && weekday === "*") {
    const step = stepOf(
      minute,
      INTERVAL_CHOICES.filter((choice) => choice.unit === "minutes"),
    );
    return step === null ? null : { kind: "interval", interval: { unit: "minutes", step } };
  }
  if (minute !== "0") {
    return null;
  }
  if (weekday === "*" && hour?.startsWith("*/") === true) {
    const step = stepOf(
      hour,
      INTERVAL_CHOICES.filter((choice) => choice.unit === "hours"),
    );
    return step === null ? null : { kind: "interval", interval: { unit: "hours", step } };
  }
  const at = plainInteger(hour);
  if (at === null || at > 23) {
    return null;
  }
  if (weekday === "*") {
    return { kind: "daily", hour: at };
  }
  const day = plainInteger(weekday);
  if (day === null || !WEEKDAY_CHOICES.some((choice) => choice.value === day)) {
    return null;
  }
  return { kind: "weekly", weekday: day, hour: at };
}

function weekdayName(value: number): string {
  return WEEKDAY_CHOICES.find((choice) => choice.value === value)?.label ?? "";
}

/** 틀에 든 일정이면 그 말이고, 아니면 표현식이다. 일정이 없으면(`null`) null 을 돌려준다. */
export function describeSchedule(expression: string | null): ScheduleText | null {
  if (expression === null) {
    return null;
  }
  const template = templateOf(expression);
  if (template === null) {
    return { text: expression, phrase: expression, raw: true };
  }
  if (template.kind === "interval") {
    const text = `${intervalLabel(template.interval)}마다`;
    return { text, phrase: text, raw: false };
  }
  const text =
    template.kind === "daily"
      ? `매일 ${atTime(template.hour)}`
      : `매주 ${weekdayName(template.weekday)} ${atTime(template.hour)}`;
  return { text, phrase: `${text}에`, raw: false };
}

const DEFAULT_DRAFT: ScheduleDraft = {
  kind: "none",
  dailyHour: 2,
  weekday: 1,
  weeklyHour: 3,
  interval: { unit: "hours", step: 6 },
  cron: "",
};

/** 저장된 일정으로 고르는 칸을 채운다. 일정이 없으면 "일정 없음", 틀에 없는 표현식이면 "직접 쓰기"다. */
export function draftOf(expression: string | null): ScheduleDraft {
  if (expression === null) {
    return DEFAULT_DRAFT;
  }
  const template = templateOf(expression);
  if (template === null) {
    return { ...DEFAULT_DRAFT, kind: "cron", cron: expression };
  }
  switch (template.kind) {
    case "daily":
      return { ...DEFAULT_DRAFT, kind: "daily", dailyHour: template.hour };
    case "weekly":
      return {
        ...DEFAULT_DRAFT,
        kind: "weekly",
        weekday: template.weekday,
        weeklyHour: template.hour,
      };
    case "interval":
      return { ...DEFAULT_DRAFT, kind: "interval", interval: template.interval };
  }
}

/** 고른 틀의 값을 다섯 칸 표현식으로 바꾼다. "일정 없음"이면 null 이다. 직접 쓴 글은 앞뒤 공백만 뗀다. */
export function expressionOf(draft: ScheduleDraft): string | null {
  switch (draft.kind) {
    case "none":
      return null;
    case "daily":
      return `0 ${String(draft.dailyHour)} * * *`;
    case "weekly":
      return `0 ${String(draft.weeklyHour)} * * ${String(draft.weekday)}`;
    case "interval":
      return draft.interval.unit === "minutes"
        ? `*/${String(draft.interval.step)} * * * *`
        : `0 */${String(draft.interval.step)} * * *`;
    case "cron":
      return draft.cron.trim();
  }
}
