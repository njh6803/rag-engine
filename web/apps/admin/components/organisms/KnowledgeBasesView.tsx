// 지식베이스 목록 화면의 본문(group-kb 명세 "화면", 그려 둔 보드 kb-list). 지식베이스 표가 선다. 아직 읽은 값이 없으면(`knowledgeBases`
// 가 null) 읽는 중이거나(`reading`) 읽지 못한 채다. 읽지 못한 알림은 화면(pages)이 그리므로 이 부품은 읽는 중 표시만 그린다. 줄의
// ⋯ 메뉴에서 고른 삭제는 처리기로 받는다.
import { Progress } from "@rag-engine/ui";
import type { KnowledgeBaseSummary } from "../../api/knowledgeBases";
import { KnowledgeBaseTable } from "./KnowledgeBaseTable";

interface KnowledgeBasesViewProps {
  /** 보일 지식베이스들. 아직 읽지 못했으면 null 이다. */
  readonly knowledgeBases: readonly KnowledgeBaseSummary[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  /** 메뉴를 처음부터 연 채 그릴 지식베이스의 이름. 사진 비교의 견본이 쓴다. */
  readonly openMenuOf?: string | undefined;
  readonly onDelete: (knowledgeBase: KnowledgeBaseSummary) => void;
}

export function KnowledgeBasesView({
  knowledgeBases,
  reading,
  openMenuOf,
  onDelete,
}: KnowledgeBasesViewProps) {
  if (knowledgeBases === null) {
    return reading ? <Progress value={null} label="지식베이스를 읽는 중" /> : null;
  }
  if (knowledgeBases.length === 0) {
    return (
      <p className="text-body text-text-muted">지식베이스가 없습니다. 지식베이스를 생성하세요.</p>
    );
  }
  return (
    <KnowledgeBaseTable
      knowledgeBases={knowledgeBases}
      openMenuOf={openMenuOf}
      onDelete={onDelete}
    />
  );
}
