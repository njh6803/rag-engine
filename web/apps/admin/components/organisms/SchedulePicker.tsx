"use client";

// 일정 고르기(admin 명세 "화면"의 일정 고르기 항목, 그려 둔 보드 cmp-schedule). 틀 다섯 가운데 하나를 고른다. 매일은 시각을,
// 매주는 요일과 시각을, 정해 둔 간격마다는 간격을 목록에서 고르고, 직접 쓰기는 다섯 칸 표현식을 적고, 일정 없음은 일정을 두지
// 않는다. 백업 예약은 이 부품을 `allowNone={false}` 로 쓰고(일정 없음 없이 넷) 틀 아래에 풀이와 다음 실행을 `footer` 로 넣는다
// (backup-upgrade 티켓 14).
// 틀마다 고른 값을 따로 들고 있어 틀을 바꿨다 돌아와도 앞에 고른 값이 남는다(`ScheduleDraft`). 고른 것을 표현식으로 바꾸는 규칙과
// 저장된 표현식을 틀로 되돌리는 규칙은 `format/schedule.ts` 에 있고, 이 부품은 고르는 칸만 그린다. 틀린 표현식의 판정은 서버가 하고
// 그 말은 `error` 로 받아 직접 쓰기 칸 아래에 보인다.
import { TextField } from "@rag-engine/ui";
import { type ReactNode, useId } from "react";
import {
  HOUR_CHOICES,
  INTERVAL_CHOICES,
  intervalLabel,
  type IntervalChoice,
  type ScheduleDraft,
  WEEKDAY_CHOICES,
} from "../../format/schedule";

interface SchedulePickerProps {
  readonly draft: ScheduleDraft;
  readonly onChange: (draft: ScheduleDraft) => void;
  /** 직접 쓴 표현식을 서버가 거절한 말. 없으면 null 이다. */
  readonly error: string | null;
  readonly disabled: boolean;
  /**
   * "일정 없음" 틀을 두는가. 기본은 둔다(원천은 일정 없이 손으로만 읽어 올 수 있다). 백업 예약은 일정이 있어야 하므로 뺀다
   * (backup-upgrade 명세 "화면", 부품 `cmp-schedule`).
   */
  readonly allowNone?: boolean;
  /** 틀 아래에 서는 칸. 기본은 시간대 안내 한 문단이다. 백업 예약은 풀이와 다음 실행 세 번을 여기에 넣는다. */
  readonly footer?: ReactNode;
}

const SELECT_CLASS =
  "h-control rounded-m border border-border-control bg-bg px-2 text-body text-text hover:border-text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring disabled:cursor-not-allowed disabled:border-border disabled:bg-bg-disabled disabled:text-text-disabled";

interface ChoiceSelectProps {
  readonly label: string;
  readonly value: string;
  readonly options: readonly { readonly value: string; readonly label: string }[];
  readonly disabled: boolean;
  readonly onChange: (value: string) => void;
}

function ChoiceSelect({ label, value, options, disabled, onChange }: ChoiceSelectProps) {
  return (
    <select
      aria-label={label}
      value={value}
      disabled={disabled}
      onChange={(event) => {
        onChange(event.currentTarget.value);
      }}
      className={SELECT_CLASS}
    >
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

const HOUR_OPTIONS = HOUR_CHOICES.map((hour) => ({
  value: String(hour.value),
  label: hour.label,
}));
const WEEKDAY_OPTIONS = WEEKDAY_CHOICES.map((day) => ({
  value: String(day.value),
  label: day.label,
}));
const INTERVAL_OPTIONS = INTERVAL_CHOICES.map((interval) => ({
  value: intervalValue(interval),
  label: intervalLabel(interval),
}));

function intervalValue(interval: IntervalChoice): string {
  return `${interval.unit}:${String(interval.step)}`;
}

/** 고른 칸의 값(글자)을 목록의 정수로 읽는다. 목록에 없는 값이면 null 이다. */
function integerOf(value: string, allowed: readonly { readonly value: number }[]): number | null {
  const parsed = Number(value);
  return allowed.some((choice) => choice.value === parsed) ? parsed : null;
}

type Kind = ScheduleDraft["kind"];

export function SchedulePicker({
  draft,
  onChange,
  error,
  disabled,
  allowNone = true,
  footer,
}: SchedulePickerProps) {
  const group = useId();
  const change = (changes: Partial<ScheduleDraft>): void => {
    onChange({ ...draft, ...changes });
  };
  const radio = (kind: Kind, label: string) => (
    <label className="flex items-center gap-2 text-body">
      <input
        type="radio"
        name={group}
        checked={draft.kind === kind}
        disabled={disabled}
        onChange={() => {
          change({ kind });
        }}
        className="m-0 accent-accent"
      />
      <span className="min-w-label-min">{label}</span>
    </label>
  );
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
      <legend className="mb-2 p-0 text-body font-medium">일정</legend>

      <div className="flex min-h-control flex-wrap items-center gap-2">
        {radio("daily", "매일")}
        <ChoiceSelect
          label="매일 시각"
          value={String(draft.dailyHour)}
          options={HOUR_OPTIONS}
          disabled={disabled}
          onChange={(value) => {
            const hour = integerOf(value, HOUR_CHOICES);
            if (hour !== null) {
              change({ kind: "daily", dailyHour: hour });
            }
          }}
        />
      </div>

      <div className="flex min-h-control flex-wrap items-center gap-2">
        {radio("weekly", "매주")}
        <ChoiceSelect
          label="요일"
          value={String(draft.weekday)}
          options={WEEKDAY_OPTIONS}
          disabled={disabled}
          onChange={(value) => {
            const weekday = integerOf(value, WEEKDAY_CHOICES);
            if (weekday !== null) {
              change({ kind: "weekly", weekday });
            }
          }}
        />
        <ChoiceSelect
          label="매주 시각"
          value={String(draft.weeklyHour)}
          options={HOUR_OPTIONS}
          disabled={disabled}
          onChange={(value) => {
            const hour = integerOf(value, HOUR_CHOICES);
            if (hour !== null) {
              change({ kind: "weekly", weeklyHour: hour });
            }
          }}
        />
      </div>

      <div className="flex min-h-control flex-wrap items-center gap-2">
        {radio("interval", "정해 둔 간격마다")}
        <ChoiceSelect
          label="간격"
          value={intervalValue(draft.interval)}
          options={INTERVAL_OPTIONS}
          disabled={disabled}
          onChange={(value) => {
            const interval = INTERVAL_CHOICES.find((choice) => intervalValue(choice) === value);
            if (interval !== undefined) {
              change({ kind: "interval", interval });
            }
          }}
        />
      </div>

      <div className="flex flex-col gap-2">
        <div className="flex min-h-control items-center">
          {radio("cron", "직접 쓰기(cron 표현식)")}
        </div>
        {draft.kind === "cron" ? (
          <div className="max-w-search-max pl-6">
            <TextField
              label="cron 표현식"
              hideLabel
              value={draft.cron}
              disabled={disabled}
              placeholder="*/30 8-18 * * 1-5"
              help="분, 시, 일, 월, 요일 다섯 칸을 띄어 씁니다."
              error={error}
              onChange={(cron) => {
                change({ cron });
              }}
            />
          </div>
        ) : null}
      </div>

      {allowNone ? (
        <div className="flex min-h-control flex-wrap items-center gap-2">
          {radio("none", "일정 없음")}
          <span className="text-small text-text-muted">
            사람이 지금 동기화를 누를 때만 읽어 옵니다.
          </span>
        </div>
      ) : null}

      {footer ?? <ScheduleTimezoneNote />}
    </fieldset>
  );
}

/** 일정 아래의 시간대 안내. 서버가 일정을 읽는 시간대를 알린다. */
export function ScheduleTimezoneNote() {
  return (
    <p className="text-small text-text-muted">
      시각은 서버의 일정 시간대(<code className="font-mono text-mono">RAG_SCHEDULE_TIMEZONE</code>
      )로 읽습니다.
    </p>
  );
}
