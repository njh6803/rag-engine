// 고르기 칸(admin 명세 "화면", 보드 doc-list 의 원천·상태 칸). 위에 늘 보이는 이름이 있고 아래에 브라우저의 `<select>` 가 선다.
// 부품 패키지에 없는 부품이라 이 앱이 짓는다. 모양은 글 입력 칸(`TextField`)의 한 줄 칸과 같다(높이 `control`, 안쪽 좌우 12px,
// 모서리 8px, 이름과 칸 사이 8px). 값은 글자이고 고른 항목의 `value` 를 돌려준다.
import { useId } from "react";

export interface SelectOption {
  readonly value: string;
  readonly label: string;
}

interface SelectFieldProps {
  readonly label: string;
  readonly value: string;
  readonly options: readonly SelectOption[];
  readonly onChange: (value: string) => void;
}

export function SelectField({ label, value, options, onChange }: SelectFieldProps) {
  const id = useId();
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <label htmlFor={id} className="text-small font-medium text-text">
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => {
          onChange(event.currentTarget.value);
        }}
        className="h-control min-w-select-min rounded-m border border-border-control bg-bg px-3 text-body text-text hover:border-text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
