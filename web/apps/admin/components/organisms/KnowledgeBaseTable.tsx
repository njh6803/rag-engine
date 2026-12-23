// 지식베이스 목록의 표(group-kb 명세 "화면", 그려 둔 보드 kb-list, kbs-m). 열은 이름(설명이 그 아래), 든 그룹, 문서, 조각, 현재 색인
// 버전이다. 지식베이스 하나가 한 줄이다. 기본 지식베이스에는 이름 옆에 "기본" 표지가 붙는다. 다시 색인해야 하는 지식베이스는
// 현재 색인 버전 옆에 경고 표지와 "재색인 필요"가, 재색인이 도는 지식베이스는 "재색인 중"이 선다. 끝 칸의 ⋯ 메뉴가 수정(지식베이스
// 하나 화면)과 삭제를 연다.
//
// 이 부품은 서버 요청을 모른다. 삭제는 처리기로 받는다.
import { Icon } from "@rag-engine/ui";
import Link from "next/link";
import type { KnowledgeBaseSummary } from "../../api/knowledgeBases";
import { groupsText, knowledgeBaseHref } from "../../format/knowledgeBases";
import { count } from "../../format/time";
import { CircleDashed } from "../atoms/CircleDashed";
import { DefaultBadge } from "../atoms/DefaultBadge";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { KnowledgeBaseMenu } from "./KnowledgeBaseMenu";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2";

/** 현재 색인 버전 칸의 덧붙임. 재색인이 돌면 그 사실이, 아니고 다시 색인해야 하면 그 사실이 선다. */
function VersionNote({ knowledgeBase }: { readonly knowledgeBase: KnowledgeBaseSummary }) {
  if (knowledgeBase.building !== null) {
    return <span className="text-small text-text-muted">재색인 중</span>;
  }
  if (knowledgeBase.reindex_reasons.length > 0) {
    return (
      <span className="flex items-center gap-1 text-small text-text-muted">
        <span className="inline-flex text-warning">
          <Icon name="triangle-alert" size="14" />
        </span>
        재색인 필요
      </span>
    );
  }
  return null;
}

interface KnowledgeBaseTableProps {
  readonly knowledgeBases: readonly KnowledgeBaseSummary[];
  /** 메뉴를 처음부터 연 채 그릴 지식베이스의 이름. 사진 비교의 견본이 쓴다. */
  readonly openMenuOf?: string | undefined;
  readonly onDelete: (knowledgeBase: KnowledgeBaseSummary) => void;
}

export function KnowledgeBaseTable({
  knowledgeBases,
  openMenuOf,
  onDelete,
}: KnowledgeBaseTableProps) {
  return (
    <ScrollRegion label="지식베이스 표">
      <table aria-label="지식베이스" className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <th scope="col" className={`${HEAD} text-left`}>
              이름
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              든 그룹
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              문서
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              조각
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              현재 색인 버전
            </th>
            <th scope="col" className="relative w-0 px-3">
              <span className="sr-only">메뉴</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {knowledgeBases.map((knowledgeBase, index) => (
            <tr key={knowledgeBase.id} className="border-b border-border last:border-b-0">
              <td className={`${CELL} min-h-row`}>
                <div className="flex flex-col">
                  <span className="flex flex-wrap items-center gap-2">
                    <Link
                      href={knowledgeBaseHref(knowledgeBase.id)}
                      className="text-accent wrap-anywhere hover:text-text"
                    >
                      {knowledgeBase.name}
                    </Link>
                    {knowledgeBase.is_default ? <DefaultBadge /> : null}
                  </span>
                  {knowledgeBase.description === "" ? null : (
                    <span className="text-small text-text-muted wrap-anywhere">
                      {knowledgeBase.description}
                    </span>
                  )}
                </div>
              </td>
              <td className={CELL}>
                {knowledgeBase.groups.length === 0 ? (
                  <span className="flex items-center gap-2 text-text-muted">
                    <CircleDashed />
                    <span>든 그룹이 없습니다</span>
                  </span>
                ) : (
                  <span className="wrap-anywhere">{groupsText(knowledgeBase.groups)}</span>
                )}
              </td>
              <td className={`${CELL} text-right`}>
                <span className="font-mono text-mono">{count(knowledgeBase.document_count)}</span>
              </td>
              <td className={`${CELL} text-right`}>
                <span className="font-mono text-mono">{count(knowledgeBase.chunk_count)}</span>
              </td>
              <td className={CELL}>
                <span className="flex flex-wrap items-center gap-3">
                  <span className="font-mono text-mono">
                    {knowledgeBase.current_index_version === null
                      ? "아직 없음"
                      : String(knowledgeBase.current_index_version.number)}
                  </span>
                  <VersionNote knowledgeBase={knowledgeBase} />
                </span>
              </td>
              <td className="px-3 text-right">
                <KnowledgeBaseMenu
                  id={knowledgeBase.id}
                  name={knowledgeBase.name}
                  isDefault={knowledgeBase.is_default}
                  above={index === knowledgeBases.length - 1 && knowledgeBases.length > 1}
                  initiallyOpen={knowledgeBase.name === openMenuOf}
                  onDelete={() => {
                    onDelete(knowledgeBase);
                  }}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}
