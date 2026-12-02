// 날짜 고르기 칸(admin 명세 "화면", 보드 try 의 갱신일 칸). 위에 늘 보이는 이름이 있고 아래에 브라우저의 `<input type="date">` 가
// 선다. 부품 패키지의 글 입력(`TextField`)은 한 줄 칸의 `type` 이 글과 비밀번호뿐이라 날짜는 이 앱이 짓는다. 모양은 `SelectField`
// 와 같다(높이 `control`, 안쪽 좌우 12px, 모서리 8px, 이름과 칸 사이 8px). 값은 `YYYY-MM-DD` 글자이고 비우면 빈 글자다.
import { useId } from "react";

interface DateFieldProps {
  readonly label: string;
  readonly value: string;
  readonly onChange: (value: string) => void;
  readonly error?: string | null;
}

export function DateField({ label, value, onChange, error = null }: DateFieldProps) {
  const id = useId();
  const noteId = `${id}-note`;
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <div className="flex min-w-0 flex-col gap-2">
        <label htmlFor={id} className="text-small font-medium text-text">
          {label}
        </label>
        <input
          id={id}
          type="date"
          value={value}
          aria-invalid={error === null ? undefined : true}
          aria-describedby={error === null ? undefined : noteId}
          onChange={(event) => {
            onChange(event.currentTarget.value);
          }}
          className={`h-control w-full min-w-0 rounded-m border bg-bg-raised px-3 text-body text-text hover:border-text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring ${error === null ? "border-border-control" : "border-danger"}`}
        />
      </div>
      {error === null ? null : (
        <p id={noteId} className="text-small text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
