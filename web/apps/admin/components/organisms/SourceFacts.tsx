// 원천 하나의 설정 요약(admin 명세 "화면", 그려 둔 보드 src-detail). 종류, 폴더, 그룹, 문서, 다음 실행이 칸 하나씩 가로로 서고
// 좁으면 줄을 바꾼다. 칸의 이름은 작고 흐린 글자이고 값은 그 아래다. 폴더와 그룹은 가져오는 원천에만 있고, 다음 실행은 일정이
// 있는 원천에만 있다. 문서의 실패와 건너뜀 개수는 문서 화면으로 가는 링크로 걸릴 자리인데, 문서 화면의 필터가 주소가 아니라
// 컴포넌트 상태라 원천을 골라 여는 링크를 걸 수 없어 글자로만 둔다(admin 23에서 링크를 하지 않기로 정했다).
import type { Source } from "../../api/sources";
import { folderOf, sourceKindLabel } from "../../format/sources";
import { count, monthDayTime } from "../../format/time";

function Fact({ name, children }: { readonly name: string; readonly children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-1 border-r border-border px-4 py-3 last:border-r-0">
      <dt className="text-small text-text-muted">{name}</dt>
      <dd className="m-0 wrap-anywhere">{children}</dd>
    </div>
  );
}

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

export function SourceFacts({ source }: { readonly source: Source }) {
  const folder = folderOf(source);
  const { failed, skipped, total } = source.documents;
  return (
    <dl className="m-0 flex flex-wrap rounded-l border border-border bg-bg-raised text-body">
      <Fact name="종류">{sourceKindLabel(source)}</Fact>
      {folder === null ? null : (
        <Fact name="폴더">
          <Mono>{folder}</Mono>
        </Fact>
      )}
      {source.group === null ? null : (
        <Fact name="그룹">
          <Mono>{source.group}</Mono>
        </Fact>
      )}
      <Fact name="문서">
        <Mono>{count(total)}</Mono>{" "}
        {failed + skipped === 0 ? null : (
          <span className="text-text-muted">
            실패 {count(failed)}, 건너뜀 {count(skipped)}
          </span>
        )}
      </Fact>
      {source.schedule === null ? null : (
        <Fact name="다음 실행">
          {source.next_run_at === null ? (
            <span className="text-text-muted">없음</span>
          ) : (
            <Mono>{monthDayTime(source.next_run_at)}</Mono>
          )}
        </Fact>
      )}
    </dl>
  );
}
