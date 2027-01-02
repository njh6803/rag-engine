// 값을 새로 읽지 못했을 때 화면 위에 그려 두는 알림(admin 명세 "화면", 그려 둔 보드 dash-error). 마지막으로 읽은 값은 그대로
// 두고, 언제부터 읽지 못하는지와 그 값을 언제 읽었는지를 알린다. 서버에 닿지 못했으면(응답이 없거나 Problem Details 가 아닌
// 응답) 서버가 돌고 있는지 확인하라고 권하고, 서버가 오류를 냈으면 그 까닭을 사람의 말로 적는다. 화면에 읽어 둔 값이 없으면
// "아래는 … 읽은 값입니다"를 빼고 까닭만 적는다. 경고(`warning`)라 화면 읽기 프로그램이 읽던 글을 끊지 않는다.
import { Alert } from "@rag-engine/ui";
import { describeFailure } from "../../api/failure";
import { clockOf } from "../../hooks/usePolledRead";

export interface ReadFailureAlertProps {
  /** 실패가 시작된 때. */
  readonly since: Date;
  /** 마지막으로 읽은 때. 한 번도 읽지 못했으면 null 이다. */
  readonly readAt: Date | null;
  /** 마지막 실패의 까닭. */
  readonly error: unknown;
}

export function ReadFailureAlert({ since, readAt, error }: ReadFailureAlertProps) {
  const { message, requestId } = describeFailure(error);
  const reachable = requestId !== null;
  const last = readAt === null ? "" : ` 아래는 ${clockOf(readAt)}에 읽은 값입니다.`;
  return (
    <Alert tone="warning" title="값을 새로 읽지 못했습니다">
      {reachable
        ? `${clockOf(since)}부터 읽지 못하고 있습니다. ${message}${last}`
        : `${clockOf(since)}부터 서버에 닿지 않습니다.${last} 서버가 돌고 있는지 확인하세요.`}
      {requestId === null ? null : (
        <>
          {" "}
          요청 식별자: <code className="font-mono text-mono wrap-anywhere">{requestId}</code>
        </>
      )}
    </Alert>
  );
}
