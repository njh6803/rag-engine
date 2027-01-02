// 여럿 가운데 하나를 고르는 붙은 단추(eval-screen 그려 둔 보드 miss 의 "보기", miss-m 의 "단계"). 고른 단추는 `aria-pressed` 이고
// 바탕과 글이 진하다. 단추 아래 줄에 덧붙일 말(`note`)이 있으면 두 줄이 된다.

export interface SegmentedOption<T extends string> {
  readonly value: T;
  readonly label: string;
  readonly note?: string;
}

interface SegmentedButtonsProps<T extends string> {
  /** 단추 묶음의 이름. */
  readonly label: string;
  readonly options: readonly SegmentedOption<T>[];
  readonly value: T;
  readonly onChange: (value: T) => void;
  /** 주어진 폭을 단추가 똑같이 나눠 채운다. */
  readonly fill?: boolean;
}

export function SegmentedButtons<T extends string>({
  label,
  options,
  value,
  onChange,
  fill = false,
}: SegmentedButtonsProps<T>) {
  return (
    <div
      role="group"
      aria-label={label}
      className={`flex overflow-hidden rounded-m border border-border-control bg-bg-raised${fill ? " self-stretch" : ""}`}
    >
      {options.map((option) => {
        const chosen = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            aria-pressed={chosen}
            onClick={() => {
              onChange(option.value);
            }}
            className={`flex min-h-control flex-col items-center justify-center whitespace-nowrap border-l border-border px-3 text-body first:border-l-0 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-focus-ring ${
              fill ? "min-w-0 flex-1 " : ""
            }${chosen ? "bg-bg-selected font-medium text-text" : "text-text-muted hover:text-text"}`}
          >
            {option.label}
            {option.note === undefined ? null : (
              <span className="text-small font-regular text-text-muted">{option.note}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
