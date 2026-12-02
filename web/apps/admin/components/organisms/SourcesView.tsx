// 원천 목록 화면의 본문(admin 명세 "화면", 그려 둔 보드 src-list). 지우거나 복구하는 작업이 도는 원천의 진행 카드, 거르기 줄,
// 원천 표가 위에서 아래로 선다. 아직 읽은 값이 없으면(`sources` 가 null) 읽는 중이거나(`reading`) 읽지 못한 채다. 읽지 못한 알림은
// 화면 문(AdminScreen)과 화면(pages)이 그리므로 이 부품은 읽는 중 표시만 그린다.
import { Card, Progress } from "@rag-engine/ui";
import type { Source } from "../../api/sources";
import { filterSources, type SourceFilter } from "../../format/sources";
import { count } from "../../format/time";
import { SourceFilters } from "./SourceFilters";
import { SourceTable } from "./SourceTable";

interface SourcesViewProps {
  /** 읽은 원천들(지운 원천도 든다). 아직 읽지 못했으면 null 이다. */
  readonly sources: readonly Source[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  readonly filter: SourceFilter;
  readonly onFilter: (filter: SourceFilter) => void;
  /** 마지막으로 읽은 때. 돌고 있는 동기화가 몇 분째인지 세는 기준이다. */
  readonly now: Date;
  /** 복구 요청이 가는 동안 참이다. */
  readonly restoring: boolean;
  readonly onRestore: (name: string) => void;
}

/** 지우거나 복구하는 원천마다 남은 문서 수를 알리는 진행 카드. */
function ChangeProgress({ sources }: { readonly sources: readonly Source[] }) {
  const changing = sources.filter((source) => source.change !== null);
  if (changing.length === 0) {
    return null;
  }
  return (
    <Card padding="4">
      <div className="flex flex-col gap-3">
        {changing.map((source) => (
          <Progress
            key={source.name}
            value={null}
            label={`${source.name}: ${source.change?.kind === "restore" ? "복구하는" : "지우는"} 중, 남은 문서 ${count(source.change?.remaining_documents ?? 0)}건`}
          />
        ))}
        <p className="text-small text-text-muted">
          복구한 문서는 곧바로 검색에 다시 나옵니다. 지우는 동안에도 검색에서는 이미 빠져 있습니다.
        </p>
      </div>
    </Card>
  );
}

export function SourcesView({
  sources,
  reading,
  filter,
  onFilter,
  now,
  restoring,
  onRestore,
}: SourcesViewProps) {
  if (sources === null) {
    return reading ? <Progress value={null} label="원천을 읽는 중" /> : null;
  }
  const shown = filterSources(sources, filter);
  return (
    <>
      <ChangeProgress sources={sources} />
      <SourceFilters filter={filter} onChange={onFilter} />
      {shown.length === 0 ? (
        <p className="text-body text-text-muted">
          {sources.length === 0 ? "아직 원천이 없습니다." : "조건에 맞는 원천이 없습니다."}
        </p>
      ) : (
        <SourceTable sources={shown} now={now} restoring={restoring} onRestore={onRestore} />
      )}
      {filter.showDeleted ? (
        <p className="text-small text-text-muted">
          지운 원천은 보관 기간 동안 복구할 수 있고, 그 뒤에는 그 원천의 문서와 함께 완전히
          지웁니다.
        </p>
      ) : null}
    </>
  );
}
