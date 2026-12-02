"use client";

// 문서 지우기 확인 창(admin 명세 "화면", 보드 doc-delete). 지우기는 파일 올리기와 수집 API로 들어온 문서에만 있다. 지우면 문서 목록에서
// 빠지고(임시 삭제) 보관 기간 안에는 "지운 문서도 보기"를 켜고 복구할 수 있다. 서버가 지우지 못했으면 이 창 안에 까닭을 보인다.
// 요청이 가는 동안에는 창을 닫지 않는다(취소 단추가 꺼지고 Esc 와 닫기 단추는 눌려도 닫지 않는다). 닫으면 그사이 연 다른 문서의
// 창을 앞 요청의 끝이 닫아 버리기 때문이다.
import { Button } from "@rag-engine/ui";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { FailureAlert } from "../molecules/FailureAlert";
import { Modal } from "../molecules/Modal";

interface DeleteDocumentDialogProps {
  /** 지울 문서의 제목. */
  readonly title: string;
  readonly pending: boolean;
  /** 지우지 못했으면 그 까닭. */
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onCancel: () => void;
}

export function DeleteDocumentDialog({
  title,
  pending,
  failure,
  onConfirm,
  onCancel,
}: DeleteDocumentDialogProps) {
  const failed = failure === null ? null : describeFailure(failure);
  return (
    <Modal
      title={`${title} 문서를 지웁니다`}
      onClose={() => {
        if (!pending) {
          onCancel();
        }
      }}
    >
      <p className="text-body">
        문서 목록에서 빠지고, 다시 올리지 않는 한 수집하지 않습니다. 30일 안에는 "지운 문서도
        보기"를 켜고 복구할 수 있습니다. 그 뒤에는 원본과 함께 완전히 지웁니다.
      </p>
      <p className="text-small text-text-muted">
        지우기는 파일 올리기와 수집 API로 들어온 문서에만 있습니다. 서버 폴더의 문서는 폴더에서
        파일을 지우면 다음 동기화가 지웁니다.
      </p>
      {failed === null ? null : (
        <FailureAlert
          title="문서를 지우지 못했습니다"
          message={failed.message}
          requestId={failed.requestId}
        />
      )}
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-4">
        <Button variant="secondary" disabled={pending} onClick={onCancel}>
          취소
        </Button>
        <Button variant="danger" loading={pending} onClick={onConfirm}>
          지우기
        </Button>
      </div>
    </Modal>
  );
}
