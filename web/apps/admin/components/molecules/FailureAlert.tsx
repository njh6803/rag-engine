// 실패 알림(admin 명세 "화면"). 부품 패키지 `Alert` 의 위험이다. 제목은 실패한 일이고, 본문은 사람의 말로 적은 까닭과 그
// 아래 고정폭의 "요청 식별자: <값>"(있을 때)다. 요청 식별자는 서버의 로그에서 같은 줄을 찾는 자리다. 서버가 준 글은 글자로만
// 그린다(HTML 로 넣지 않는다).
import { Alert } from "@rag-engine/ui";
import type { ReactNode } from "react";

interface FailureAlertProps {
  readonly title: string;
  /** 실패의 까닭. 사람의 말이다. */
  readonly message: string;
  /** 서버가 준 요청 식별자. 서버에 닿지 못했으면 null 이다. */
  readonly requestId: string | null;
  /** 요청 식별자 아래에 더할 것. */
  readonly children?: ReactNode;
}

export function FailureAlert({ title, message, requestId, children = null }: FailureAlertProps) {
  return (
    <Alert tone="danger" title={title}>
      <div className="flex flex-col gap-1">
        <span className="whitespace-pre-wrap">{message}</span>
        {requestId === null ? null : (
          <span>
            요청 식별자: <code className="font-mono text-mono wrap-anywhere">{requestId}</code>
          </span>
        )}
        {children}
      </div>
    </Alert>
  );
}
