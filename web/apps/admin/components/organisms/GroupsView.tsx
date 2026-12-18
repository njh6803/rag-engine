// 그룹 화면의 본문(group-kb 명세 "화면", 그려 둔 보드 group-list). 그룹 표가 선다. 아직 읽은 값이 없으면(`groups` 가 null) 읽는 중이거나
// (`reading`) 읽지 못한 채다. 읽지 못한 알림은 화면(pages)이 그리므로 이 부품은 읽는 중 표시만 그린다.
import { Progress } from "@rag-engine/ui";
import type { Group } from "../../api/groups";
import { GroupTable } from "./GroupTable";

interface GroupsViewProps {
  /** 보일 그룹들. 아직 읽지 못했으면 null 이다. */
  readonly groups: readonly Group[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  /** 메뉴를 처음부터 연 채 그릴 그룹의 이름. 사진 비교의 견본이 쓴다. */
  readonly openMenuOf?: string | undefined;
  readonly onEdit: (group: Group) => void;
  readonly onDelete: (group: Group) => void;
}

export function GroupsView({ groups, reading, openMenuOf, onEdit, onDelete }: GroupsViewProps) {
  if (groups === null) {
    return reading ? <Progress value={null} label="그룹을 읽는 중" /> : null;
  }
  if (groups.length === 0) {
    return <p className="text-body text-text-muted">그룹이 없습니다. 그룹을 생성하세요.</p>;
  }
  return <GroupTable groups={groups} openMenuOf={openMenuOf} onEdit={onEdit} onDelete={onDelete} />;
}
