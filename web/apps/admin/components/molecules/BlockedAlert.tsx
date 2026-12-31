// 도는 평가나 판정이 있어 삭제할 수 없다는 알림(eval-screen 티켓 13, 24, 그려 둔 보드 set-delete-busy, kb-delete-busy). 평가
// 세트와 지식베이스와 평가 실행의 삭제 창이 함께 쓴다. 단추는 막는 것의 갈래대로 "평가 취소"나 "판정 취소"다.

import { Alert, Button } from "@rag-engine/ui";

/** 삭제를 막는 평가나 판정의 알림에 적을 말, 단추의 글과 처리기. */
export interface BlockedNotice {
  readonly title: string;
  readonly body: string;
  readonly action: "평가 취소" | "판정 취소";
  readonly onCancel: () => void;
}

export function BlockedAlert({ title, body, action, onCancel }: BlockedNotice) {
  return (
    <Alert
      tone="danger"
      title={title}
      actions={
        <Button variant="secondary" onClick={onCancel}>
          {action}
        </Button>
      }
    >
      {body}
    </Alert>
  );
}
