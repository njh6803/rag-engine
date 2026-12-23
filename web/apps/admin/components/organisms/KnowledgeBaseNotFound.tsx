// 없는 지식베이스의 안내(group-kb 명세 "화면", 티켓 06). 주소의 UUID 가 가리키는 지식베이스가 없거나 삭제됐을 때 지식베이스 하나 화면
// 자리에 서고, 지식베이스 목록으로 가는 링크를 둔다.
import Link from "next/link";

export function KnowledgeBaseNotFound() {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-title">지식베이스를 찾을 수 없습니다</h1>
      <p className="text-body text-text-muted">
        주소의 지식베이스가 없거나 삭제되었습니다. 지식베이스 목록에서 다시 찾으세요.
      </p>
      <Link href="/knowledge-bases" className="text-body text-accent hover:text-text">
        지식베이스 목록으로
      </Link>
    </div>
  );
}
