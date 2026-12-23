// 최소 점수 기본값 칸(지식베이스 생성 창과 하나 화면의 설정 절이 같이 쓴다). 오류 문장이 칸 아래에 서는 경우와 리랭커 스위치 아래에
// 서는 경우가 있어 글 입력 칸(`TextField`)을 쓰지 않고 짓는다. 입력 칸 너비는 쓰임새 토큰 `cell-min` 이고, 이름 글은 칸 너비를 따르지
// 않고 둘레 열의 너비를 쓴다(이름이 칸보다 길어도 줄이 잘리지 않는다).
import { Icon } from "@rag-engine/ui";
import { useId } from "react";

interface MinScoreFieldProps {
  readonly value: string;
  readonly onChange: (value: string) => void;
  readonly disabled: boolean;
  /** 이름 옆에 "선택"을 붙인다. 생성 창의 칸이 그렇고, 설정 절의 칸은 붙이지 않는다. */
  readonly optional?: boolean;
  /** 칸에 걸린 오류 문장. 리랭커 규칙의 거절이면 문장은 스위치 아래에 서고 이 칸은 위험 테두리만 가진다. */
  readonly error: string | null;
  readonly invalid: boolean;
  /** 리랭커 규칙의 거절 문장이 선 요소의 id. 칸의 설명에 함께 잇는다. */
  readonly rerankerNoteId: string | null;
}

export function MinScoreField({
  value,
  onChange,
  disabled,
  optional = false,
  error,
  invalid,
  rerankerNoteId,
}: MinScoreFieldProps) {
  const id = useId();
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;
  const describedBy = [error === null ? null : errorId, helpId, rerankerNoteId]
    .filter((part) => part !== null)
    .join(" ");
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex min-w-0 flex-col gap-2">
        <label htmlFor={id} className="text-small font-medium text-text">
          최소 점수 기본값{" "}
          {optional ? (
            <span className="inline-block font-regular text-text-muted">선택</span>
          ) : null}
        </label>
        <input
          id={id}
          type="text"
          inputMode="decimal"
          value={value}
          placeholder="예: 0.30"
          disabled={disabled}
          aria-invalid={invalid ? true : undefined}
          aria-describedby={describedBy}
          onChange={(event) => {
            onChange(event.currentTarget.value);
          }}
          className={`block h-control w-cell-min rounded-m border bg-bg-raised px-3 font-mono text-mono text-text placeholder:text-text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring disabled:cursor-not-allowed disabled:border-border disabled:bg-bg-disabled disabled:text-text-disabled ${invalid ? "border-danger" : "border-border-control hover:border-text-muted"}`}
        />
      </div>
      {error === null ? null : (
        <p id={errorId} className="flex items-center gap-1 text-small text-danger">
          <Icon name="circle-x" size="14" />
          {error}
        </p>
      )}
      <p id={helpId} className="text-small text-text-muted">
        리랭커 점수가 이보다 낮은 조각은 검색 결과에서 뺍니다. 리랭커를 쓸 때만 둘 수 있습니다.
      </p>
    </div>
  );
}
