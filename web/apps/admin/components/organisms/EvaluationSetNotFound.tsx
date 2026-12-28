// 없는 평가 세트의 안내(eval-screen 티켓 07). 주소의 UUID 가 가리키는 세트가 없거나 삭제됐을 때 세트 화면 자리에 서고, 평가
// 세트 목록으로 가는 링크를 둔다.
import Link from "next/link";

export function EvaluationSetNotFound() {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-title">평가 세트를 찾을 수 없습니다.</h1>
      <p className="text-body text-text-muted">
        주소의 평가 세트가 없거나 삭제되었습니다. 평가 세트 목록에서 다시 찾으세요.
      </p>
      <Link href="/evaluations?tab=sets" className="text-body text-accent hover:text-text">
        평가 세트 목록으로
      </Link>
    </div>
  );
}
