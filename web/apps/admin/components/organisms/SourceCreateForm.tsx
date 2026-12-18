"use client";

// 원천 만들기 양식(admin 명세 "화면", 그려 둔 보드 src-create). 위에서 아래로 이름, 폴더 고르기와 연결 확인, 그룹, 일정, 제외 패턴,
// 만들기와 취소다. 그룹 칸은 그림의 글자 칸이 아니라 그룹 이름 목록에서 고르는 칸이다(명세 "화면 그림과 이 명세"). 서버가 거절한
// 까닭은 그 칸 아래에 사람의 말로 보인다(`issues`). 폴더 고르기는 요청을 아는 쪽이 만들어 `picker` 로 넘긴다.
//
// 이 부품은 서버 요청을 모른다. 칸의 값은 쓰는 쪽이 들고(`value`), 바뀔 때마다 `onChange` 로 새 값을 받는다.
import { Button, TextField } from "@rag-engine/ui";
import type { ReactNode } from "react";
import type { Group } from "../../api/folders";
import type { ScheduleDraft } from "../../format/schedule";
import type { SourceIssues } from "../../format/sourceIssues";
import type { CheckOutcome } from "../../hooks/queries/sources/folders";
import { CheckResult } from "../molecules/CheckResult";
import { LinkButton } from "../molecules/LinkButton";
import { SelectField } from "../molecules/SelectField";
import { SchedulePicker } from "./SchedulePicker";

/** 양식의 값. 그룹은 고른 그룹의 UUID 이고, 빈 글자이면 기본 그룹을 고른 것으로 본다(`effectiveGroup`). */
export interface SourceCreateValue {
  readonly name: string;
  readonly folder: string;
  readonly group: string;
  /** 제외 패턴. 한 줄에 하나씩 쓴 글이다. */
  readonly excludeText: string;
  readonly schedule: ScheduleDraft;
}

/**
 * 칸에 보이는 그룹의 UUID. 아직 고르지 않았으면 기본 그룹이다(이름순 첫 그룹이 아니다). 목록에 기본
 * 그룹이 없으면 첫 그룹이고, 목록이 비었으면 빈 글자다.
 */
export function effectiveGroup(value: SourceCreateValue, groups: readonly Group[]): string {
  if (value.group !== "") {
    return value.group;
  }
  return (groups.find((group) => group.is_default) ?? groups[0])?.id ?? "";
}

interface SourceCreateFormProps {
  readonly value: SourceCreateValue;
  readonly onChange: (value: SourceCreateValue) => void;
  /** 읽은 그룹들. 아직 읽지 못했으면 null 이다. */
  readonly groups: readonly Group[] | null;
  readonly issues: SourceIssues;
  /** 만드는 요청이 가는 동안 참이다. */
  readonly pending: boolean;
  /** 폴더 고르기. 요청을 아는 쪽이 만든다. */
  readonly picker: ReactNode;
  readonly check: { readonly pending: boolean; readonly outcome: CheckOutcome | null };
  readonly onCheck: () => void;
  readonly onSubmit: () => void;
}

export function SourceCreateForm({
  value,
  onChange,
  groups,
  issues,
  pending,
  picker,
  check,
  onCheck,
  onSubmit,
}: SourceCreateFormProps) {
  const set = (changes: Partial<SourceCreateValue>): void => {
    onChange({ ...value, ...changes });
  };
  // 사람에게는 이름이 보이고 서버에는 UUID 가 간다.
  const options = (groups ?? []).map((group) => ({ value: group.id, label: group.name }));
  return (
    <form
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
      className="m-0 flex max-w-form-max flex-col gap-6"
    >
      <TextField
        label="이름"
        value={value.name}
        disabled={pending}
        help="만든 뒤에는 바꿀 수 없습니다."
        error={issues.name ?? null}
        onChange={(name) => {
          set({ name });
        }}
      />

      <div className="flex flex-col gap-2">
        <span className="text-small font-medium text-text">폴더</span>
        {picker}
        <div className="flex flex-wrap items-center gap-3">
          {issues.folder === undefined ? null : (
            <p role="alert" className="text-small text-danger">
              {issues.folder}
            </p>
          )}
          <span className="ml-auto">
            <Button
              variant="secondary"
              loading={check.pending}
              disabled={pending}
              onClick={onCheck}
            >
              연결 확인
            </Button>
          </span>
        </div>
        {check.outcome === null ? null : <CheckResult outcome={check.outcome} />}
      </div>

      <SelectField
        label="그룹"
        value={effectiveGroup(value, groups ?? [])}
        options={options.length === 0 ? [{ value: "", label: "기본 그룹" }] : options}
        disabled={pending || options.length === 0}
        help="이 원천이 가져온 문서가 속하는 그룹입니다. 접근 그룹을 쓰는 설치에서는 이 그룹에 연결된 접근 그룹만 문서를 봅니다."
        error={issues.group ?? null}
        onChange={(group) => {
          set({ group });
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

      <TextField
        variant="multi"
        rows={3}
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

      <div className="flex flex-wrap items-center gap-3 border-t border-border pt-4">
        <Button type="submit" variant="primary" loading={pending}>
          만들기
        </Button>
        <LinkButton href="/sources">취소</LinkButton>
        <span className="text-small text-text-muted">
          만든 뒤 원천 화면에서 지금 동기화를 누르면 곧바로 읽어 옵니다.
        </span>
      </div>
    </form>
  );
}
