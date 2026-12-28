// 고르기 칸(admin 명세 "화면", 보드 doc-list 의 원천·상태 칸). 위에 늘 보이는 이름이 있고 아래에 브라우저의 `<select>` 가 선다.
// 부품 패키지에 없는 부품이라 이 앱이 짓는다. 모양은 글 입력 칸(`TextField`)의 한 줄 칸과 같다(높이 `control`, 안쪽 좌우 12px,
// 모서리 8px, 이름과 칸 사이 8px). 값은 글자이고 고른 항목의 `value` 를 돌려준다. 칸 아래의 한 줄은 도움말이고, 오류가 있으면
// 그 글이 도움말의 자리를 차지한다(`TextField` 와 같다).
import { useId } from "react";

export interface SelectOption {
  readonly value: string;
  readonly label: string;
}

interface SelectFieldProps {
  readonly label: string;
  /** 이름을 화면에서만 숨긴다. 칸의 접근 이름은 그대로 `label` 이다. */
  readonly hideLabel?: boolean;
  readonly value: string;
  readonly options: readonly SelectOption[];
  readonly onChange: (value: string) => void;
  readonly disabled?: boolean;
  readonly help?: string;
  readonly error?: string | null;
}

export function SelectField({
  label,
  hideLabel = false,
  value,
  options,
  onChange,
  disabled = false,
  help,
  error = null,
}: SelectFieldProps) {
  const id = useId();
  const noteId = `${id}-note`;
  const note = error ?? help ?? null;
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <div className="flex min-w-0 flex-col gap-2">
        <label
          htmlFor={id}
          className={`text-small font-medium text-text${hideLabel ? " sr-only" : ""}`}
        >
          {label}
        </label>
        <select
          id={id}
          value={value}
          disabled={disabled}
          aria-invalid={error === null ? undefined : true}
          aria-describedby={note === null ? undefined : noteId}
          onChange={(event) => {
            onChange(event.currentTarget.value);
          }}
          className={`h-control min-w-select-min rounded-m border bg-bg px-3 text-body text-text hover:border-text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring disabled:cursor-not-allowed disabled:border-border disabled:bg-bg-disabled disabled:text-text-disabled ${error === null ? "border-border-control" : "border-danger"}`}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>
      {note === null ? null : (
        <p
          id={noteId}
          className={`text-small ${error === null ? "text-text-muted" : "text-danger"}`}
        >
          {note}
        </p>
      )}
    </div>
  );
}
