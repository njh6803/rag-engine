// LLM 판정의 확인 창(eval-screen 명세 "LLM 관련성 판정"과 "화면", 그려 둔 보드 judge-confirm). 판정할 것과 많아야 보내는 건수를
// 보이고, 질의와 조각의 글이 설치 밖으로 나간다는 것을 알린다. 예상 비용은 보이지 않는다. 서버 요청은 모르고 처리기로 받는다.
// 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지 않는다.

import { Alert, Button } from "@rag-engine/ui";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { JUDGED_RANKS, judgeConfirmCount } from "../../format/evaluationJudgments";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { TermRow } from "../molecules/TermRow";

interface EvaluationJudgeDialogProps {
  /** 판정하는 단계의 이름("리랭크 뒤", "합친 뒤"). */
  readonly stage: string;
  /** 그 실행이 잰 질의의 수(평가할 수 없음을 뺀 것). */
  readonly measuredQueries: number;
  readonly knowledgeBaseName: string;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function EvaluationJudgeDialog({
  stage,
  measuredQueries,
  knowledgeBaseName,
  pending,
  failure,
  onConfirm,
  onClose,
}: EvaluationJudgeDialogProps) {
  const rejected = failure === null ? null : describeFailure(failure);
  return (
    <Dialog
      title="LLM으로 관련성을 판정합니다"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="primary" loading={pending} onClick={onConfirm}>
            판정 시작
          </Button>
        </>
      }
    >
      {rejected === null ? null : (
        <FailureAlert
          title="판정을 걸지 못했습니다"
          message={rejected.message}
          requestId={rejected.requestId}
        />
      )}
      <dl className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-4 py-3 text-body">
        <TermRow term="판정할 것">{`${stage} 위쪽 ${String(JUDGED_RANKS)}개 조각`}</TermRow>
        <TermRow term="보내는 건수">{judgeConfirmCount(measuredQueries)}</TermRow>
      </dl>
      <Alert tone="warning" title="질의와 조각의 글이 설치 밖의 LLM으로 나갑니다">
        {`${knowledgeBaseName} 지식베이스는 LLM으로 내보내기를 허용한 상태입니다.`}
      </Alert>
      <p className="text-small text-text-muted">
        판정은 참고용 숫자와 빠진 정답 후보를 붙입니다. 적중률과 MRR은 바뀌지 않습니다. 시작한
        뒤에도 취소할 수 있습니다.
      </p>
    </Dialog>
  );
}
