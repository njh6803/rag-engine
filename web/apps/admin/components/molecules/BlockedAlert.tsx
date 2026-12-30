// 도는 평가가 있어 삭제할 수 없다는 알림(eval-screen 티켓 13, 그려 둔 보드 set-delete-busy, kb-delete-busy). 평가 세트와
// 지식베이스의 삭제 창이 함께 쓴다.

import { Alert, Button } from "@rag-engine/ui";

/** 삭제를 막는 평가의 알림에 적을 말과 "평가 취소"의 처리기. */
export interface BlockedNotice {
  readonly title: string;
  readonly body: string;
  readonly onCancel: () => void;
}

export function BlockedAlert({ title, body, onCancel }: BlockedNotice) {
  return (
    <Alert
      tone="danger"
      title={title}
      actions={
        <Button variant="secondary" onClick={onCancel}>
          평가 취소
        </Button>
      }
    >
      {body}
    </Alert>
  );
}
