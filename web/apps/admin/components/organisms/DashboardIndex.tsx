// 대시보드의 색인 칸(admin 명세 "화면", group-kb 티켓 06, 그려 둔 보드 dash). 지식베이스마다 한 줄씩 선 표다. 열은 지식베이스(이름은
// 그 지식베이스 하나 화면으로 가는 링크, 기본 지식베이스에는 "기본" 표지), 현재 색인 버전(다시 색인해야 하면 경고 표지), 조각이다.
// 만드는 중인 색인 버전이 있으면 그 진행을 이름 아래 한 줄로 적는다. 다시 색인할 때가 되었다는 알림과 검색이 멈췄다는 알림은 위의
// 확인 필요 상자(`DashboardAttention`)가 맡는다. 이 부품은 서버 요청을 모른다.
import { Card, Icon } from "@rag-engine/ui";
import Link from "next/link";
import type { KnowledgeBase } from "../../api/dashboard";
import { buildingText } from "../../format/dashboard";
import { currentVersionText, knowledgeBaseHref } from "../../format/knowledgeBases";
import { count } from "../../format/time";
import { DefaultBadge } from "../atoms/DefaultBadge";
import { ScrollRegion } from "../molecules/ScrollRegion";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2";

function Row({ knowledgeBase }: { readonly knowledgeBase: KnowledgeBase }) {
  const building = buildingText(knowledgeBase);
  const needed = knowledgeBase.reindex_reasons.length > 0;
  return (
    <tr className="border-b border-border last:border-b-0">
      <td className={CELL}>
        <div className="flex flex-col gap-1">
          <span className="flex flex-wrap items-center gap-2">
            <Link
              href={knowledgeBaseHref(knowledgeBase.id)}
              className="text-accent wrap-anywhere hover:text-text"
            >
              {knowledgeBase.name}
            </Link>
            {knowledgeBase.is_default ? <DefaultBadge /> : null}
          </span>
          {building === null ? null : (
            <span className="text-small text-text-muted">{building}</span>
          )}
        </div>
      </td>
      <td className={CELL}>
        <span className="flex items-center gap-2">
          <span className="font-mono text-mono">{currentVersionText(knowledgeBase)}</span>
          {needed ? (
            <span className="inline-flex text-warning">
              <Icon name="triangle-alert" size="14" label="재색인 필요" />
            </span>
          ) : null}
        </span>
      </td>
      <td className={`${CELL} text-right`}>
        <span className="font-mono text-mono">{count(knowledgeBase.chunk_count)}</span>
      </td>
    </tr>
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
          <>
            <ScrollRegion label="색인 표">
              <table aria-label="색인" className="w-full border-collapse text-table">
                <thead>
                  <tr className="border-b border-border bg-bg">
                    <th scope="col" className={`${HEAD} text-left`}>
                      지식베이스
                    </th>
                    <th scope="col" className={`${HEAD} text-left`}>
                      현재 색인 버전
                    </th>
                    <th scope="col" className={`${HEAD} text-right`}>
                      조각
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {knowledgeBases.map((knowledgeBase) => (
                    <Row key={knowledgeBase.id} knowledgeBase={knowledgeBase} />
                  ))}
                </tbody>
              </table>
            </ScrollRegion>
            <Link href="/knowledge-bases" className="text-body text-accent hover:text-text">
              지식베이스 화면으로
            </Link>
          </>
        )}
      </Card>
    </section>
  );
}
