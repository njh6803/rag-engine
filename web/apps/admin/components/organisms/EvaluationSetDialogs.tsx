"use client";

// 평가 세트의 생성·수정 창과 삭제 확인 창, 질의의 삭제 확인 창(eval-screen 명세 "화면"의 "평가 세트", 그려 둔 보드 set-delete).
// 서버 요청은 모르고 처리기로 받는다. 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지 않는다. 삭제 창은 함께 삭제되는 평가
// 실행의 수를 보이고, 삭제를 막는 평가나 판정이 있으면 삭제를 누를 수 없고 "평가 취소"나 "판정 취소"를 보인다(set-delete-busy). 일정의 수는 일정
// 화면의 티켓이 더한다.

import { Button, TextField } from "@rag-engine/ui";
import { useId } from "react";
import { exportPath, type SetFields } from "../../api/evaluations";
import type { RunsToDelete } from "../../api/evaluations/runs";
import type { SchedulesToDelete } from "../../api/evaluations/schedules";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { schedulesToDeleteText } from "../../format/evaluationSchedules";
import { runsToDeleteText } from "../../format/evaluationRuns";
import { exportFileName } from "../../format/evaluationCsv";
import type { SetIssues } from "../../format/evaluationForms";
import { count } from "../../format/time";
import { BlockedAlert, type BlockedNotice } from "../molecules/BlockedAlert";
import { Dialog } from "../molecules/Dialog";
import { DownloadLink } from "../molecules/DownloadLink";
import { FailureAlert } from "../molecules/FailureAlert";

function DialogFailure({
  title,
  failure,
  message: chosen,
}: {
  readonly title: string;
  readonly failure: RequestFailure | null;
  readonly message?: string | undefined;
}) {
  if (failure === null) {
    return null;
  }
  const { message, requestId } = describeFailure(failure);
  return <FailureAlert title={title} message={chosen ?? message} requestId={requestId} />;
}

interface SetFormDialogProps {
  readonly mode: "create" | "edit";
  readonly value: SetFields;
  readonly onChange: (value: SetFields) => void;
  readonly issues: SetIssues;
  readonly pending: boolean;
  /** 칸을 가리지 못한 실패. 창 위쪽의 알림으로 보인다. */
  readonly failure: RequestFailure | null;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

/** 평가 세트의 이름과 설명을 적는 창. 생성 창이고 수정 창이다. */
export function EvaluationSetFormDialog({
  mode,
  value,
  onChange,
  issues,
  pending,
  failure,
  onSubmit,
  onClose,
}: SetFormDialogProps) {
  const formId = useId();
  const creating = mode === "create";
  return (
    <Dialog
      title={creating ? "평가 세트 생성" : "평가 세트 수정"}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button type="submit" form={formId} variant="primary" loading={pending}>
            {creating ? "생성" : "저장"}
          </Button>
        </>
      }
    >
      <DialogFailure
        title={creating ? "평가 세트를 생성하지 못했습니다" : "평가 세트를 수정하지 못했습니다"}
        failure={issues.rest === undefined ? null : failure}
        message={issues.rest}
      />
      <form
        id={formId}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
        className="m-0 flex flex-col gap-6"
      >
        {/* 칸에서 Enter 를 누르면 브라우저는 폼 안의 제출 단추를 누른 것으로 친다. 보이는 단추는 창 아래(폼 밖)에 있어, 보이지 않는 제출 단추를 하나 둔다. */}
        <button type="submit" hidden />
        <TextField
          label="이름"
          value={value.name}
          disabled={pending}
          error={issues.name ?? null}
          onChange={(name) => {
            onChange({ ...value, name });
          }}
        />
        <TextField
          label="설명"
          optional
          value={value.description}
          disabled={pending}
          error={issues.description ?? null}
          onChange={(description) => {
            onChange({ ...value, description });
          }}
        />
      </form>
    </Dialog>
  );
}

interface SetDeleteDialogProps {
  readonly id: string;
  readonly name: string;
  readonly queryCount: number;
  /** 함께 삭제되는 평가 실행. 읽기 전이면 null 이고 삭제를 누를 수 없다. */
  readonly runs: RunsToDelete | null;
  /** 함께 삭제되는 일정. 읽기 전이면 null 이다. */
  readonly schedules: SchedulesToDelete | null;
  /** 삭제를 막는 평가나 판정이 있으면 그 알림의 말. */
  readonly blocked: BlockedNotice | null;
  /** 지워지는 것을 읽지 못한 까닭. 읽히면 null 이다. */
  readonly readFailure: RequestFailure | null;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function EvaluationSetDeleteDialog({
  id,
  name,
  queryCount,
  runs,
  schedules,
  blocked,
  readFailure,
  pending,
  failure,
  onConfirm,
  onClose,
}: SetDeleteDialogProps) {
  return (
    <Dialog
      title={`${name} 평가 세트를 삭제합니다`}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            {blocked === null ? "취소" : "닫기"}
          </Button>
          <Button
            variant="danger"
            loading={pending}
            disabled={runs === null || blocked !== null}
            onClick={onConfirm}
          >
            평가 세트 삭제
          </Button>
        </>
      }
    >
      <DialogFailure title="평가 세트를 삭제하지 못했습니다" failure={failure} />
      <DialogFailure title="지워지는 것을 읽지 못했습니다" failure={readFailure} />
      {blocked === null ? null : <BlockedAlert {...blocked} />}
      <dl className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-3 py-2 text-body">
        <div className="flex justify-between gap-3">
          <dt className="text-text-muted">질의</dt>
          <dd className="m-0 font-mono text-mono">{`${count(queryCount)}건`}</dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-text-muted">함께 삭제되는 평가 실행</dt>
          <dd className="m-0 text-right font-mono text-mono">
            {runs === null
              ? readFailure === null
                ? "읽는 중"
                : "읽지 못했습니다"
              : runsToDeleteText(runs)}
          </dd>
        </div>
        <div className="flex justify-between gap-3">
          <dt className="text-text-muted">함께 삭제되는 일정</dt>
          <dd className="m-0 text-right font-mono text-mono">
            {schedules === null
              ? readFailure === null
                ? "읽는 중"
                : "읽지 못했습니다"
              : schedulesToDeleteText(schedules)}
          </dd>
        </div>
      </dl>
      <p className="text-body">
        평가 세트와 그 세트로 돌린 평가 실행, 일정을 바로 삭제합니다. 되돌릴 수 없습니다. 문서와
        지식베이스는 그대로 남습니다.
      </p>
      <div>
        <DownloadLink href={exportPath(id)} fileName={exportFileName(name)}>
          먼저 CSV로 내려받기
        </DownloadLink>
      </div>
    </Dialog>
  );
}

interface QueryDeleteDialogProps {
  readonly query: string;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function EvaluationQueryDeleteDialog({
  query,
  pending,
  failure,
  onConfirm,
  onClose,
}: QueryDeleteDialogProps) {
  return (
    <Dialog
      title="질의를 삭제합니다"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="danger" loading={pending} onClick={onConfirm}>
            질의 삭제
          </Button>
        </>
      }
    >
      <DialogFailure title="질의를 삭제하지 못했습니다" failure={failure} />
      <p className="text-body wrap-anywhere">{query}</p>
      <p className="text-body">이 질의를 삭제합니다. 지난 평가 실행에는 그때의 사본이 남습니다.</p>
    </Dialog>
  );
}
