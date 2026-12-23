"use client";

// 문서 목록의 거르기(admin 명세 "화면", 보드 doc-list). 제목이나 키로 찾는 칸, 원천 고르기, 그룹 고르기, 상태 고르기, "지운 문서도 보기"
// 스위치다. 상태는 화면의 문서 상태 여섯(대기, 수집 중, 성공, 지식베이스 없음, 건너뜀, 실패)이고 임시 삭제는 따로 둔 스위치로만 본다.
import { Switch, TextField } from "@rag-engine/ui";
import type { OverallStatus } from "../../api/documents";
import type { Group } from "../../api/groups";
import { SelectField, type SelectOption } from "../molecules/SelectField";

const ALL = "";

const STATUS_OPTIONS: readonly SelectOption[] = [
  { value: ALL, label: "모든 상태" },
  { value: "waiting", label: "대기" },
  { value: "ingesting", label: "수집 중" },
  { value: "indexed", label: "성공" },
  { value: "no_knowledge_base", label: "지식베이스 없음" },
  { value: "skipped", label: "건너뜀" },
  { value: "failed", label: "실패" },
];

/** 고른 값이 거를 수 있는 상태인지 가려 읽는다. 아니면 null(모든 상태)이다. */
export function statusOf(value: string): OverallStatus | null {
  switch (value) {
    case "waiting":
    case "ingesting":
    case "indexed":
    case "no_knowledge_base":
    case "skipped":
    case "failed":
      return value;
    default:
      return null;
  }
}

interface DocumentFiltersProps {
  readonly search: string;
  readonly onSearch: (search: string) => void;
  /** 고를 수 있는 원천의 이름. */
  readonly sources: readonly string[];
  /** 고른 원천. null 이면 모든 원천이다. */
  readonly source: string | null;
  readonly onSource: (source: string | null) => void;
  /** 고를 수 있는 그룹. 아직 읽지 못했으면 null 이다. */
  readonly groups: readonly Pick<Group, "id" | "name">[] | null;
  /** 고른 그룹의 UUID. null 이면 모든 그룹이다. */
  readonly group: string | null;
  readonly onGroup: (group: string | null) => void;
  readonly status: OverallStatus | null;
  readonly onStatus: (status: OverallStatus | null) => void;
  readonly includeDeleted: boolean;
  readonly onIncludeDeleted: (include: boolean) => void;
}

export function DocumentFilters({
  search,
  onSearch,
  sources,
  source,
  onSource,
  groups,
  group,
  onGroup,
  status,
  onStatus,
  includeDeleted,
  onIncludeDeleted,
}: DocumentFiltersProps) {
  const sourceOptions: readonly SelectOption[] = [
    { value: ALL, label: "모든 원천" },
    ...sources.map((name) => ({ value: name, label: name })),
  ];
  // 값은 UUID 이고 사람에게는 이름이 보인다. 주소의 질의로 받은 UUID 가 목록에 없으면(아직 읽지 못했거나 지운 그룹) 고른 칸이
  // "모든 그룹" 으로 보이지 않게 그 UUID 를 항목으로 남긴다.
  const known = groups ?? [];
  const groupOptions: readonly SelectOption[] = [
    { value: ALL, label: "모든 그룹" },
    ...known.map((entry) => ({ value: entry.id, label: entry.name })),
    ...(group === null || known.some((entry) => entry.id === group)
      ? []
      : [{ value: group, label: groups === null ? "그룹을 읽는 중" : "알 수 없는 그룹" }]),
  ];
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="max-w-search-max min-w-search-min flex-1">
        <TextField
          label="제목이나 키"
          placeholder="제목이나 키로 찾기"
          value={search}
          onChange={onSearch}
        />
      </div>
      <SelectField
        label="원천"
        value={source ?? ALL}
        options={sourceOptions}
        onChange={(value) => {
          onSource(value === ALL ? null : value);
        }}
      />
      <SelectField
        label="그룹"
        value={group ?? ALL}
        options={groupOptions}
        onChange={(value) => {
          onGroup(value === ALL ? null : value);
        }}
      />
      <SelectField
        label="상태"
        value={status ?? ALL}
        options={STATUS_OPTIONS}
        onChange={(value) => {
          onStatus(statusOf(value));
        }}
      />
      <div className="ml-auto flex min-h-control items-center">
        <Switch label="지운 문서도 보기" checked={includeDeleted} onChange={onIncludeDeleted} />
      </div>
    </div>
  );
}
