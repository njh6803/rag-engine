// 원천 목록 위의 거르기 줄(admin 명세 "화면", 그려 둔 보드 src-list). 이름으로 찾는 칸, 종류와 상태를 고르는 칸, 오른쪽 끝의
// "지운 원천도 보기" 스위치다. 값은 쓰는 쪽(화면)이 들고, 이 부품은 바뀐 값을 알릴 뿐이다.
import { Switch, TextField } from "@rag-engine/ui";
import type { KindFilter, SourceFilter, StatusFilter } from "../../format/sources";

const KINDS: readonly { readonly value: KindFilter; readonly text: string }[] = [
  { value: "all", text: "모든 종류" },
  { value: "server", text: "서버 폴더" },
  { value: "api", text: "수집 API" },
  { value: "upload", text: "파일 올리기" },
];

const STATUSES: readonly { readonly value: StatusFilter; readonly text: string }[] = [
  { value: "all", text: "모든 상태" },
  { value: "failed", text: "실패" },
  { value: "syncing", text: "동기화 중" },
  { value: "paused", text: "일시 중지" },
];

const SELECT =
  "h-control min-w-cell-min rounded-m border border-border-control bg-bg px-3 text-body text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

interface SourceFiltersProps {
  readonly filter: SourceFilter;
  readonly onChange: (filter: SourceFilter) => void;
}

export function SourceFilters({ filter, onChange }: SourceFiltersProps) {
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="max-w-form min-w-cell-max flex-1">
        <TextField
          label="이름"
          placeholder="이름으로 찾기"
          value={filter.name}
          onChange={(name) => {
            onChange({ ...filter, name });
          }}
        />
      </div>
      <label className="flex flex-col gap-2">
        <span className="text-small font-medium">종류</span>
        <select
          className={SELECT}
          value={filter.kind}
          onChange={(event) => {
            const picked = KINDS.find((kind) => kind.value === event.currentTarget.value);
            onChange({ ...filter, kind: picked?.value ?? "all" });
          }}
        >
          {KINDS.map((kind) => (
            <option key={kind.value} value={kind.value}>
              {kind.text}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-2">
        <span className="text-small font-medium">상태</span>
        <select
          className={SELECT}
          value={filter.status}
          onChange={(event) => {
            const picked = STATUSES.find((status) => status.value === event.currentTarget.value);
            onChange({ ...filter, status: picked?.value ?? "all" });
          }}
        >
          {STATUSES.map((status) => (
            <option key={status.value} value={status.value}>
              {status.text}
            </option>
          ))}
        </select>
      </label>
      <div className="ml-auto flex min-h-control items-center">
        <Switch
          label="지운 원천도 보기"
          checked={filter.showDeleted}
          onChange={(showDeleted) => {
            onChange({ ...filter, showDeleted });
          }}
        />
      </div>
    </div>
  );
}
