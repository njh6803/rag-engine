// 그룹 화면이 서버의 거절을 칸마다의 말로 바꾸고, 보이는 글을 정하는 규칙(group-kb 명세 "화면"의 오류 문장 표, 티켓 05). 서버의
// 422 는 칸의 위치(`loc`)를 싣고, 서버가 준 `msg` 는 영어일 수 있어 화면에 그대로 보이지 않는다. 문장은 명세가 정한 것이다.

import { describeFailure, type RequestFailure } from "../api/failure";
import type { Group } from "../api/groups";
import { count } from "./time";

/** 사람의 말을 보일 칸. `rest` 는 칸을 가리지 못한 실패이고 창 위쪽의 위험 알림에 보인다. */
export interface GroupIssues {
  readonly name?: string;
  readonly description?: string;
  readonly rest?: string;
}

export const NAME_RULE =
  "이름은 1자 이상 50자 이하로 적습니다. 줄 바꿈과 UUID 모양의 글자는 쓸 수 없습니다.";
export const DESCRIPTION_RULE = "설명은 500자 이하로 적습니다.";
export const NAME_TAKEN = "같은 이름의 그룹이 이미 있습니다.";
/** 창이나 화면을 연 사이 그룹이 삭제됐을 때(서버는 404 `group_not_found`). */
export const GROUP_DELETED = "이 그룹이 삭제되었습니다. 목록을 다시 확인하세요.";

const FALLBACK = "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.";

/** 422 의 칸 하나. `loc` 에서 이 화면이 아는 칸 이름을 찾아 그 칸의 말을 정한다. */
function fieldIssue(loc: readonly (string | number)[]): GroupIssues {
  if (loc.includes("name")) {
    return { name: NAME_RULE };
  }
  if (loc.includes("description")) {
    return { description: DESCRIPTION_RULE };
  }
  return { rest: FALLBACK };
}

/** 실패를 칸마다의 말로 나눈다. 같은 칸의 말이 여럿이면 처음 것만 쓴다. */
export function issuesOf(failure: RequestFailure): GroupIssues {
  if (failure.issues.length > 0) {
    let found: GroupIssues = {};
    for (const issue of failure.issues) {
      found = { ...fieldIssue(issue.loc), ...found };
    }
    return found;
  }
  switch (failure.problem?.code) {
    case "group_name_taken":
      return { name: NAME_TAKEN };
    case "group_not_found":
      return { rest: GROUP_DELETED };
    default:
      return { rest: describeFailure(failure).message };
  }
}

/** 삭제하려고 누른 그룹을 서버에서 다시 읽다 없는 그룹으로 알게 된 것인가. */
export function isGone(failure: RequestFailure | null): boolean {
  return failure?.problem?.code === "group_not_found";
}

/** 보관 기간이 끝나는 날. `12-28` 꼴이고 화면의 시간대다(삭제 거부 창, 보드 group-delete-denied). */
export function endDate(iso: string): string {
  const at = new Date(iso);
  const two = (value: number): string => String(value).padStart(2, "0");
  return `${two(at.getMonth() + 1)}-${two(at.getDate())}`;
}

/** 그룹이 든 지식베이스 이름들. 쉼표로 잇는다. 어느 지식베이스에도 들지 않았으면 빈 글이다. */
export function knowledgeBaseNames(group: Pick<Group, "knowledge_bases">): string {
  return group.knowledge_bases.map((knowledgeBase) => knowledgeBase.name).join(", ");
}

/** 어느 지식베이스에도 들지 않은 그룹인가. 그런 그룹의 문서는 검색되지 않는다. */
export function isUnused(group: Pick<Group, "knowledge_bases">): boolean {
  return group.knowledge_bases.length === 0;
}

/** 파일 올리기 창의 그룹 칸 아래에 보이는 경고(보드 doc-upload). 든 지식베이스가 있으면 null 이다. */
export function unsearchableWarning(group: Pick<Group, "name" | "knowledge_bases">): string | null {
  return isUnused(group)
    ? `${group.name} 그룹은 어느 지식베이스에도 들어 있지 않아 올린 문서가 검색되지 않습니다.`
    : null;
}

/** 원천 설정의 그룹 칸 아래에 보이는 경고(group-kb 명세 "화면 그림과 이 명세"). */
export function unsearchableSourceWarning(
  group: Pick<Group, "name" | "knowledge_bases">,
): string | null {
  return isUnused(group)
    ? `${group.name} 그룹은 어느 지식베이스에도 들어 있지 않아 이 원천의 문서가 검색되지 않습니다.`
    : null;
}

/** `from` 그룹이 든 적 없는 지식베이스를 `to` 그룹이 들고 있는가. 있으면 옮긴 문서의 조각을 거기에 새로 만든다. */
export function addsKnowledgeBases(
  from: Pick<Group, "knowledge_bases">,
  to: Pick<Group, "knowledge_bases">,
): boolean {
  const inFrom = new Set(from.knowledge_bases.map((knowledgeBase) => knowledgeBase.id));
  return to.knowledge_bases.some((knowledgeBase) => !inFrom.has(knowledgeBase.id));
}

/**
 * 원천 그룹 바꾸기 확인 창의 줄들(그려 둔 보드 src-group-confirm, group-kb 티켓 11). 옮길 문서 수와, 지식베이스마다 문서가
 * 그대로인지 빠지는지 새로 만들어지는지를 두 그룹이 든 지식베이스로 정한다. 두 그룹이 함께 든 지식베이스에서는 문서가 그대로다.
 */
export function moveLinesOf(
  documents: number,
  from: Pick<Group, "name" | "knowledge_bases">,
  to: Pick<Group, "name" | "knowledge_bases">,
): readonly string[] {
  const inFrom = new Set(from.knowledge_bases.map((knowledgeBase) => knowledgeBase.id));
  const inTo = new Set(to.knowledge_bases.map((knowledgeBase) => knowledgeBase.id));
  const names = (group: Pick<Group, "knowledge_bases">, keep: (id: string) => boolean): string =>
    group.knowledge_bases
      .filter((knowledgeBase) => keep(knowledgeBase.id))
      .map((knowledgeBase) => knowledgeBase.name)
      .join(", ");
  const kept = names(from, (id) => inTo.has(id));
  const removed = names(from, (id) => !inTo.has(id));
  const added = names(to, (id) => !inFrom.has(id));
  // 지식베이스마다의 일은 시안처럼 한 항목에 이어 적는다.
  const changes = [
    ...(kept === ""
      ? []
      : [`${kept} 지식베이스에는 두 그룹이 모두 들어 있어 이 문서들이 그대로 검색됩니다.`]),
    ...(removed === "" ? [] : [`${removed} 지식베이스에서는 이 문서들의 조각이 빠집니다.`]),
    ...(added === "" ? [] : [`${added} 지식베이스에는 이 문서들의 조각을 새로 만듭니다.`]),
    ...(isUnused(to)
      ? [`${to.name} 그룹은 어느 지식베이스에도 들어 있지 않아 옮긴 뒤에는 검색되지 않습니다.`]
      : []),
  ].join(" ");
  return [
    `문서 ${count(documents)}건이 ${from.name}에서 ${to.name} 그룹으로 옮겨집니다.`,
    ...(changes === "" ? [] : [changes]),
    ...(added === ""
      ? []
      : [
          `옮기는 동안 이 문서들이 수집 중으로 보이고, ${added}에서는 새 조각이 다 생길 때까지 일부가 검색에 나오지 않습니다.`,
        ]),
  ];
}

const UUID_SHAPE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** 그룹 하나 화면의 주소가 UUID 모양인가. 아니면 서버에 묻지 않고 "찾을 수 없습니다"를 보인다(서버는 UUID 가 아닌 글에 422 로 답한다). */
export function isUuidShape(value: string): boolean {
  return UUID_SHAPE.test(value);
}

/**
 * 문서 목록 주소의 `group` 질의에서 그룹의 UUID 를 가려 읽는다(화면 4). UUID 모양이 아니면 null(모든 그룹)이다. 서버의 `group`
 * 질의는 UUID 만 받아 다른 글을 보내면 422 가 나기 때문이다.
 */
export function groupParamOf(search: string): string | null {
  const value = new URLSearchParams(search).get("group");
  return value !== null && UUID_SHAPE.test(value) ? value.toLowerCase() : null;
}

/** 파일 올리기 창이 그룹을 고르는 첫 선택. 기본 그룹이고, 없으면 목록의 첫 그룹이다. */
export function defaultGroupOf(groups: readonly Group[]): Group | null {
  return groups.find((group) => group.is_default) ?? groups[0] ?? null;
}
