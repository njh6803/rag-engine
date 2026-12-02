"use client";

// 원천의 설정 양식(admin 명세 "화면", 그려 둔 보드 src-settings). 이름과 종류는 만든 뒤에 바꿀 수 없어 읽기만 하고, 폴더, 제외
// 패턴, 일정을 고친다. 그룹은 읽기 전용이다. 폴더는 지금 값을 보이고 "폴더 고르기"를 누르면 그 아래에 폴더 고르기가 펼쳐진다
// (요청을 아는 쪽이 만들어 `picker` 로 넘긴다). 연결 확인은 저장해 둔 설정으로 폴더를 한 번 읽어 보고 결과를 그 자리에 보인다.
// 바꾼 설정은 다음 동기화부터 쓴다. 서버가 거절한 까닭은 그 칸 아래에 사람의 말로 보인다(`issues`).
//
// 이 부품은 서버 요청을 모른다. 칸의 값은 쓰는 쪽이 들고, 바뀔 때마다 `onChange` 로 새 값을 받는다.
import { Button, TextField } from "@rag-engine/ui";
import { type ReactNode, useState } from "react";
import type { Source } from "../../api/sources";
import { type SettingsValue } from "../../format/sourceSettings";
import type { SourceIssues } from "../../format/sourceIssues";
import { sourceKindLabel } from "../../format/sources";
import { monthDayTime } from "../../format/time";
import type { CheckOutcome } from "../../hooks/queries/sources/folders";
import { CheckResult } from "../molecules/CheckResult";
import { NavGlyph } from "../molecules/NavItem";
import { SchedulePicker } from "./SchedulePicker";

interface SourceSettingsFormProps {
  readonly source: Source;
  readonly value: SettingsValue;
  readonly onChange: (value: SettingsValue) => void;
  readonly issues: SourceIssues;
  /** 저장하는 요청이 가는 동안 참이다. */
  readonly pending: boolean;
  /** 서버가 가진 값과 다른 칸이 있는가. 없으면 저장과 되돌리기를 누를 수 없다. */
  readonly changed: boolean;
  /** 방금 저장했다. 칸을 고치면 걷힌다. */
  readonly saved: boolean;
  /** 폴더 고르기. 요청을 아는 쪽이 만든다. */
  readonly picker: ReactNode;
  readonly check: { readonly pending: boolean; readonly outcome: CheckOutcome | null };
  readonly onCheck: () => void;
  readonly onSubmit: () => void;
  readonly onReset: () => void;
}

export function SourceSettingsForm({
  source,
  value,
  onChange,
  issues,
  pending,
  changed,
  saved,
  picker,
  check,
  onCheck,
  onSubmit,
  onReset,
}: SourceSettingsFormProps) {
  const [picking, setPicking] = useState(false);
  const set = (changes: Partial<SettingsValue>): void => {
    onChange({ ...value, ...changes });
  };
  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
      className="m-0 flex max-w-form-max flex-col gap-6"
    >
      <dl className="m-0 flex flex-wrap rounded-l border border-border bg-bg-raised text-body">
        <div className="flex min-w-0 flex-col gap-1 border-r border-border px-4 py-3">
          <dt className="text-small text-text-muted">이름</dt>
          <dd className="m-0 font-mono text-mono wrap-anywhere">{source.name}</dd>
        </div>
        <div className="flex min-w-0 flex-col gap-1 px-4 py-3">
          <dt className="text-small text-text-muted">종류</dt>
          <dd className="m-0">{sourceKindLabel(source)}</dd>
        </div>
      </dl>
      <p className="-mt-4 text-small text-text-muted">
        이름과 종류는 원천을 만든 뒤에 바꿀 수 없습니다.
      </p>

      <div className="flex flex-col gap-2">
        <span id="settings-folder" className="text-small font-medium text-text">
          폴더
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-labelledby="settings-folder"
            className="flex h-control min-w-0 flex-1 items-center gap-2 rounded-m border border-border-control bg-bg-raised px-3 font-mono text-mono"
          >
            <span className="text-text-muted">
              <NavGlyph>
                <path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z" />
              </NavGlyph>
            </span>
            <span className="min-w-0 truncate">{value.folder}</span>
          </div>
          <Button
            variant="secondary"
            disabled={pending}
            aria-expanded={picking}
            onClick={() => {
              setPicking((open) => !open);
            }}
          >
            {picking ? "폴더 고르기 닫기" : "폴더 고르기"}
          </Button>
          <Button variant="secondary" loading={check.pending} disabled={pending} onClick={onCheck}>
            연결 확인
          </Button>
        </div>
        <span className="text-small text-text-muted">
          서버에 정해 둔 원천 폴더 아래의 폴더입니다. 연결 확인은 저장해 둔 폴더를 읽어 봅니다.
        </span>
        {issues.folder === undefined ? null : (
          <p role="alert" className="text-small text-danger">
            {issues.folder}
          </p>
        )}
        {check.outcome === null ? null : <CheckResult outcome={check.outcome} />}
        {picking ? picker : null}
      </div>

      <TextField
        label="그룹"
        value={source.group ?? ""}
        disabled
        help="이 원천이 가져온 문서가 속하는 그룹입니다. 만든 뒤에는 바꿀 수 없습니다."
      />

      <TextField
        variant="multi"
        rows={4}
        label="제외 패턴"
        optional
        value={value.excludeText}
        disabled={pending}
        placeholder="**/~$*"
        help="한 줄에 하나씩 씁니다. 경로나 이름이 맞는 파일은 받지 않습니다."
        error={issues.excludePatterns ?? null}
        onChange={(excludeText) => {
          set({ excludeText });
        }}
      />

      <SchedulePicker
        draft={value.schedule}
        disabled={pending}
        error={issues.schedule ?? null}
        onChange={(schedule) => {
          set({ schedule });
        }}
      />
      {source.schedule === null || source.next_run_at === null ? null : (
        <p className="-mt-4 text-small text-text-muted">
          저장한 일정의 다음 실행은{" "}
          <span className="font-mono text-mono">{monthDayTime(source.next_run_at)}</span>입니다.
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3 border-t border-border pt-4">
        <Button type="submit" variant="primary" loading={pending} disabled={!changed && !pending}>
          저장
        </Button>
        <Button variant="secondary" disabled={!changed || pending} onClick={onReset}>
          되돌리기
        </Button>
        <span className="text-small text-text-muted">
          {saved ? "저장했습니다. " : ""}바꾼 설정은 다음 동기화부터 씁니다.
        </span>
      </div>
    </form>
  );
}
