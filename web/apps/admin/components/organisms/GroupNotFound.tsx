// 없는 그룹의 안내(group-kb 명세 "화면", 티켓 05). 주소의 UUID 가 가리키는 그룹이 없거나 삭제됐을 때 그룹 하나 화면 자리에 서고,
// 그룹 목록으로 가는 링크를 둔다.
import Link from "next/link";

export function GroupNotFound() {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-title">그룹을 찾을 수 없습니다</h1>
      <p className="text-body text-text-muted">
        주소의 그룹이 없거나 삭제되었습니다. 그룹 목록에서 다시 찾으세요.
      </p>
      <Link href="/groups" className="text-body text-accent hover:text-text">
        그룹 목록으로
      </Link>
    </div>
  );
}
