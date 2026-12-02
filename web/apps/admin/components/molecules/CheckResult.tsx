// 연결 확인의 결과(admin 명세 "화면", 그려 둔 보드 src-check). 폴더를 한 번 읽어 본 결과를 그 자리에 알린다. 읽었으면 정보
// 알림이고 확인한 때를 고정폭으로 적는다. 읽지 못했으면 위험 알림이고 까닭을 사람의 말로 적는다. 서버가 준 글은 글자로만 그린다.
import { Alert } from "@rag-engine/ui";
import { clockOf } from "../../hooks/usePolledRead";
import type { CheckOutcome } from "../../hooks/queries/sources/folders";

export function CheckResult({ outcome }: { readonly outcome: CheckOutcome }) {
  const time = (
    <span className="text-small text-text-muted">
      확인한 때 <span className="font-mono text-mono">{clockOf(outcome.at)}</span>
    </span>
  );
  if (outcome.ok) {
    return (
      <Alert tone="info" title="폴더를 읽었습니다">
        <div className="flex flex-col gap-1">
          <span>서버가 이 폴더를 읽을 수 있습니다. 문서는 바꾸지 않았습니다.</span>
          {time}
        </div>
      </Alert>
    );
  }
  return (
    <Alert tone="danger" title="폴더를 읽을 수 없습니다">
      <div className="flex flex-col gap-1">
        <span className="whitespace-pre-wrap">{outcome.message}</span>
        {time}
      </div>
    </Alert>
  );
}
