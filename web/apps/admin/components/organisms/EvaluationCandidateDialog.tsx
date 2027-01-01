// 후보를 기대 근거에 추가하는 창(eval-screen 명세 "화면"의 "LLM 판정과 빠진 정답 후보", 그려 둔 보드 cand-add). 조각의 글을 끌어
// 고르면 글귀 칸에 들어가고, 칸에 바로 적을 수도 있다. 평가 세트를 직접 고쳐야 풀리는 거절에는 그 세트로 가는 길을 둔다. 서버
// 요청은 모르고 처리기로 받는다. 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지 않는다.

import { Button, TextField } from "@rag-engine/ui";
import Link from "next/link";
import { useEffect, useId, useRef, useState } from "react";
import type { CandidateEvidenceBody, EvaluationCandidate } from "../../api/evaluations/runs";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { EMPTY_PASSAGE, needsSetEdit, passageRejection } from "../../format/evaluationCandidates";
import { STYLE_LABEL } from "../../format/evaluations";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { TermRow } from "../molecules/TermRow";
import { DocumentName, ExpectedEvidence, GONE_TEXT, SectionPath } from "./EvaluationQueryParts";

const KINDS = [
  { value: "passage", label: "글귀를 골라 추가" },
  { value: "document", label: "문서만으로 추가" },
] as const;

interface EvaluationCandidateDialogProps {
  readonly candidate: EvaluationCandidate;
  /** 후보가 나온 평가 세트. */
  readonly setId: string;
  readonly setName: string;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: (body: CandidateEvidenceBody) => void;
  readonly onClose: () => void;
}

/** 조각의 글. 끌어 고른 부분을 `onPick` 으로 넘긴다. */
function PieceText({
  text,
  picking,
  pending,
  onPick,
}: {
  readonly text: string | null;
  /** 글귀를 고르는 방식인가. */
  readonly picking: boolean;
  /** 요청이 가는 중이다. 잠근 글귀 칸을 끌어 고른 글로 바꾸지 않는다. */
  readonly pending: boolean;
  readonly onPick: (picked: string) => void;
}) {
  const id = useId();
  const paragraph = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    if (!picking || pending) {
      return undefined;
    }
    const pick = (): void => {
      const selection = window.getSelection();
      const node = paragraph.current;
      if (
        selection === null ||
        node === null ||
        selection.isCollapsed ||
        !node.contains(selection.anchorNode) ||
        !node.contains(selection.focusNode)
      ) {
        return;
      }
      const picked = selection.toString().trim();
      if (picked !== "") {
        onPick(picked);
      }
    };
    document.addEventListener("selectionchange", pick);
    return () => {
      document.removeEventListener("selectionchange", pick);
    };
  }, [picking, pending, onPick]);

  return (
    <div role="group" aria-labelledby={id} className="flex flex-col gap-2">
      <span id={id} className="text-small font-medium">
        조각의 글
      </span>
      <p
        ref={paragraph}
        className="m-0 rounded-m border border-border bg-bg px-4 py-3 text-body break-normal whitespace-pre-wrap wrap-anywhere"
      >
        {text ?? GONE_TEXT}
      </p>
      {picking ? (
        <span className="text-small text-text-muted">글을 끌어 고르면 아래 칸에 들어갑니다.</span>
      ) : null}
    </div>
  );
}

export function EvaluationCandidateDialog({
  candidate,
  setId,
  setName,
  pending,
  failure,
  onConfirm,
  onClose,
}: EvaluationCandidateDialogProps) {
  const radioName = useId();
  const [kind, setKind] = useState<CandidateEvidenceBody["kind"]>("passage");
  const [passage, setPassage] = useState("");
  // 글귀를 고친 뒤에는 앞 요청의 칸 잘못을 걷는다.
  const [dismissed, setDismissed] = useState(false);
  const [empty, setEmpty] = useState(false);

  const [pick] = useState(() => (picked: string): void => {
    setPassage(picked);
    setDismissed(true);
    setEmpty(false);
  });

  const rejected = passageRejection(failure);
  const fieldError = empty ? EMPTY_PASSAGE : dismissed ? null : rejected;
  const alert = failure === null || rejected !== null ? null : describeFailure(failure);

  const submit = (): void => {
    if (kind === "document") {
      onConfirm({ kind });
      return;
    }
    if (passage.trim() === "") {
      setEmpty(true);
      return;
    }
    setDismissed(false);
    onConfirm({ kind, passage });
  };

  return (
    <Dialog
      title="기대 근거에 추가"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="primary" loading={pending} onClick={submit}>
            추가
          </Button>
        </>
      }
    >
      {alert === null || failure === null ? null : (
        <FailureAlert
          title="기대 근거에 추가하지 못했습니다"
          message={alert.message}
          requestId={alert.requestId}
        >
          {needsSetEdit(failure) ? (
            <Link href={`/evaluations/sets/${setId}`} className="underline hover:text-text">
              평가 세트 열기
            </Link>
          ) : null}
        </FailureAlert>
      )}
      <dl className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-4 py-3 text-body">
        <TermRow term="질의">
          <span>{candidate.query}</span>
          <span className="text-small text-text-muted">{STYLE_LABEL[candidate.style]}</span>
        </TermRow>
        <TermRow term="조각">
          <span className="flex min-w-0 flex-col gap-1">
            <DocumentName hit={candidate} />
            <SectionPath hit={candidate} />
          </span>
        </TermRow>
        <TermRow term="지금의 기대 근거">
          {candidate.target_evidence === null ? (
            <span className="text-small text-text-muted">
              평가 세트에서 이 질의를 찾지 못했습니다
            </span>
          ) : (
            <ExpectedEvidence
              query={{ evidence: candidate.target_evidence }}
              knowledgeBase={null}
              shape="both"
            />
          )}
        </TermRow>
      </dl>
      <fieldset className="m-0 flex flex-wrap gap-4 border-0 p-0">
        <legend className="mb-2 p-0 text-small font-medium">추가하는 방식</legend>
        {KINDS.map((option) => (
          <label key={option.value} className="flex items-center gap-2 text-body">
            <input
              type="radio"
              name={radioName}
              checked={kind === option.value}
              disabled={pending}
              onChange={() => {
                setKind(option.value);
              }}
            />
            {option.label}
          </label>
        ))}
      </fieldset>
      <PieceText
        text={candidate.text}
        picking={kind === "passage"}
        pending={pending}
        onPick={pick}
      />
      {kind === "passage" ? (
        <TextField
          variant="multi"
          label="글귀"
          value={passage}
          disabled={pending}
          help="칸에서 바로 다듬을 수도 있습니다. 저장할 때 문서에 있는지 확인합니다."
          error={fieldError}
          onChange={(next) => {
            setPassage(next);
            setDismissed(true);
            setEmpty(false);
          }}
        />
      ) : null}
      <p className="text-small text-text-muted">{`${setName} 평가 세트의 이 질의에 기대 근거가 하나 더해집니다. 지금 보는 평가의 숫자는 바뀌지 않습니다.`}</p>
    </Dialog>
  );
}
