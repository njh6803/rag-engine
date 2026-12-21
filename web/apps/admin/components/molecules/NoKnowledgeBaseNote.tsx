// 문서 목록 위의 안내 한 줄(group-kb 티켓 12, 그려 둔 보드 doc-list). 거른 그룹이 어느 지식베이스에도 들어 있지 않으면
// (목록에 문서가 있는지와 상태 거르기와 상관없이) 그 그룹의 문서들이 검색되지 않는다고 알리고, 지식베이스 목록으로 가는 링크를 둔다.
import Link from "next/link";

interface NoKnowledgeBaseNoteProps {
  /** 거른 그룹의 이름. */
  readonly group: string;
}

export function NoKnowledgeBaseNote({ group }: NoKnowledgeBaseNoteProps) {
  return (
    <p className="flex flex-wrap items-center gap-2 text-body text-text-muted">
      <span className="wrap-anywhere">
        {group} 그룹은 어느 지식베이스에도 들어 있지 않아 이 문서들이 검색되지 않습니다.
      </span>
      <Link href="/knowledge-bases" className="text-accent hover:text-text">
        그룹을 지식베이스에 넣기
      </Link>
    </p>
  );
}
