// 그룹 목록의 표(group-kb 명세 "화면", 그려 둔 보드 group-list). 열은 이름(설명이 그 아래), 든 지식베이스, 문서, 원천이고 끝 칸의
// ⋯ 메뉴가 수정과 삭제를 연다. 그룹 하나가 한 줄이다. 기본 그룹에는 이름 옆에 "기본" 표지가 붙는다. 어느 지식베이스에도 들지 않은
// 그룹은 점선 원과 함께 그 사실을 흐린 글로 보인다(그런 그룹의 문서는 검색되지 않는다).
//
// 지식베이스 이름은 이 티켓에서는 링크 없이 글자로 보인다. 지식베이스 하나 화면은 다음 티켓이 연다.
// 이 부품은 서버 요청을 모른다. 수정과 삭제는 처리기로 받는다.
import Link from "next/link";
import type { Group } from "../../api/groups";
import { count } from "../../format/time";
import { isUnused, knowledgeBaseNames } from "../../format/groups";
import { CircleDashed } from "../atoms/CircleDashed";
import { DefaultBadge } from "../atoms/DefaultBadge";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { GroupMenu } from "./GroupMenu";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3 py-2";

interface GroupTableProps {
  readonly groups: readonly Group[];
  /** 메뉴를 처음부터 연 채 그릴 그룹의 이름. 사진 비교의 견본이 쓴다. */
  readonly openMenuOf?: string | undefined;
  readonly onEdit: (group: Group) => void;
  readonly onDelete: (group: Group) => void;
}

export function GroupTable({ groups, openMenuOf, onEdit, onDelete }: GroupTableProps) {
  return (
    <ScrollRegion label="그룹 표">
      <table aria-label="그룹" className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <th scope="col" className={`${HEAD} text-left`}>
              이름
            </th>
            <th scope="col" className={`${HEAD} text-left`}>
              든 지식베이스
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              문서
            </th>
            <th scope="col" className={`${HEAD} text-right`}>
              원천
            </th>
            <th scope="col" className="relative w-0 px-3">
              <span className="sr-only">메뉴</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {groups.map((group, index) => (
            <tr key={group.id} className="border-b border-border last:border-b-0">
              <td className={`${CELL} min-h-row`}>
                <div className="flex flex-col">
                  <span className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/groups/${group.id}`}
                      className="text-accent wrap-anywhere hover:text-text"
                    >
                      {group.name}
                    </Link>
                    {group.is_default ? <DefaultBadge /> : null}
                  </span>
                  {group.description === "" ? null : (
                    <span className="text-small text-text-muted wrap-anywhere">
                      {group.description}
                    </span>
                  )}
                </div>
              </td>
              <td className={CELL}>
                {isUnused(group) ? (
                  <span className="flex items-center gap-2 text-text-muted">
                    <CircleDashed />
                    <span>어느 지식베이스에도 들어 있지 않습니다</span>
                  </span>
                ) : (
                  <span className="wrap-anywhere">{knowledgeBaseNames(group)}</span>
                )}
              </td>
              <td className={`${CELL} text-right`}>
                <span className="font-mono text-mono">{count(group.document_count)}</span>
              </td>
              <td className={`${CELL} text-right`}>
                <span className="font-mono text-mono">{count(group.source_count)}</span>
              </td>
              <td className="px-3 text-right">
                <GroupMenu
                  name={group.name}
                  isDefault={group.is_default}
                  above={index === groups.length - 1 && groups.length > 1}
                  initiallyOpen={group.name === openMenuOf}
                  onEdit={() => {
                    onEdit(group);
                  }}
                  onDelete={() => {
                    onDelete(group);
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
