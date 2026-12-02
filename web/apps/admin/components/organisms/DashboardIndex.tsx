// 대시보드의 색인 칸(admin 명세 "화면", 그려 둔 보드 dash). 지식베이스마다 현재 색인 버전과 조각 수를 보이고, 만드는 중인 색인
// 버전이 있으면 그 진행을 한 줄로 적는다. 지식베이스 설정이 바뀌어 다시 색인할 때가 되었으면 그것도 한 줄로 알린다. 이 부품은 서버
// 요청을 모른다.
import { Card } from "@rag-engine/ui";
import type { KnowledgeBase } from "../../api/dashboard";
import { buildingText } from "../../format/dashboard";
import { count } from "../../format/time";

function Row({ term, children }: { readonly term: string; readonly children: string }) {
  return (
    <div className="flex justify-between gap-3">
      <dt className="text-text-muted">{term}</dt>
      <dd className="font-mono text-mono">{children}</dd>
    </div>
  );
}

function Base({ knowledgeBase }: { readonly knowledgeBase: KnowledgeBase }) {
  const building = buildingText(knowledgeBase);
  const version = knowledgeBase.current_index_version;
  return (
    <div className="flex flex-col gap-2">
      <dl className="flex flex-col gap-2 text-body">
        <Row term="지식베이스">{knowledgeBase.name}</Row>
        <Row term="현재 색인 버전">{version === null ? "아직 없음" : String(version.number)}</Row>
        <Row term="조각">{count(knowledgeBase.chunk_count)}</Row>
      </dl>
      <p className="text-small text-text-muted">
        {building ?? "만드는 중인 색인 버전이 없습니다."}
      </p>
      {knowledgeBase.reindex_needed ? (
        <p className="text-small text-text-muted">
          설정이 바뀌어 지금의 색인 버전과 달라졌습니다. 다시 색인하면 새 설정이 적용됩니다.
        </p>
      ) : null}
    </div>
  );
}

export function DashboardIndex({
  knowledgeBases,
}: {
  readonly knowledgeBases: readonly KnowledgeBase[];
}) {
  return (
    <section aria-labelledby="dashboard-index" className="min-w-0">
      <Card padding="4">
        <h2 id="dashboard-index" className="text-body font-semibold">
          색인
        </h2>
        {knowledgeBases.length === 0 ? (
          <p className="text-small text-text-muted">아직 지식베이스가 없습니다.</p>
        ) : (
          knowledgeBases.map((knowledgeBase) => (
            <Base key={knowledgeBase.name} knowledgeBase={knowledgeBase} />
          ))
        )}
      </Card>
    </section>
  );
}
