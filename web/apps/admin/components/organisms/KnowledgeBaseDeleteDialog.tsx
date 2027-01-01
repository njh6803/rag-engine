"use client";

// 지식베이스 삭제 확인 창(group-kb 명세 "화면", 화면 24, 그려 둔 보드 kb-delete). 지식베이스 하나 화면의 삭제 절과 목록 줄의 ⋯ 메뉴가
// 연다. 지워지는 조각의 수, 이 지식베이스를 가리키는 reader 토큰의 수, 현재 색인 버전, 함께 삭제되는 평가 실행과 일정의 수를 칸에 보이고, 남는 것(문서, 원본, 그룹, 평가 세트, 토큰)을
// 적은 뒤 "지식베이스 삭제" 를 누르면 삭제한다.
//
// 이 부품은 서버 요청을 모른다. 수는 쓰는 쪽이 창을 열 때 지식베이스 하나의 응답을 다시 읽어 넘기고(`facts`), 처음 읽는 동안과 처음부터
// 읽지 못했을 때는 `facts` 가 null 이고 `status` 가 그 사실을 알린다. 그동안 삭제 단추는 눌리지 않는다. 읽은 뒤의 다시 읽기가 실패하면
// 앞서 읽은 값을 둔 채 `staleRead` 로 알린다. 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지 않는다. 실패하면 창이 열린 채 위쪽의
// 위험 알림에 까닭이 선다. 도는 평가나 판정이 삭제를 막으면 삭제를 누를 수 없고 "평가 취소"나 "판정 취소"를 보인다(eval-screen 명세, 그려 둔 보드
// kb-delete-busy).
import { Alert, Button } from "@rag-engine/ui";
import type { RunsToDelete } from "../../api/evaluations/runs";
import type { SchedulesToDelete } from "../../api/evaluations/schedules";
import { runsToDeleteText } from "../../format/evaluationRuns";
import { schedulesToDeleteText } from "../../format/evaluationSchedules";
import { count } from "../../format/time";
import { BlockedAlert, type BlockedNotice } from "../molecules/BlockedAlert";
import { Dialog } from "../molecules/Dialog";
import { ReadFailureAlert, type ReadFailureAlertProps } from "../molecules/ReadFailureAlert";

/** 삭제하기 전에 보일 값. 지식베이스 하나의 응답에서 읽은 값이다. */
export interface DeletionFacts {
  readonly chunks: number;
  /** 이 지식베이스를 범위에 적은, 회수되지 않은 reader 토큰의 수. */
  readonly readerTokens: number;
  /** 현재 색인 버전의 글. 없으면 "아직 없음" 이다. */
  readonly version: string;
  /** 든 그룹의 이름들. */
  readonly groupNames: readonly string[];
  /** 함께 삭제되는 평가 실행. */
  readonly evaluationRuns: RunsToDelete;
  /** 함께 삭제되는 평가 일정. */
  readonly evaluationSchedules: SchedulesToDelete;
}

/** 값을 읽지 못한 동안의 상태. 읽는 중과 읽기 실패다. */
export type DeletionStatus = "reading" | "failed";

const STATUS_TEXT: Readonly<Record<DeletionStatus, string>> = {
  reading: "지워지는 것의 수를 읽는 중입니다.",
  failed: "지워지는 것의 수를 읽지 못했습니다. 창을 닫고 다시 여세요.",
};

interface KnowledgeBaseDeleteDialogProps {
  readonly knowledgeBaseName: string;
  /** 지워지는 것의 수. 아직 읽지 못했으면 null 이다. */
  readonly facts: DeletionFacts | null;
  /** `facts` 가 null 인 까닭. 값을 읽었으면 없다. */
  readonly status?: DeletionStatus;
  readonly pending: boolean;
  /** 마지막 시도가 실패한 까닭의 말. 없으면 null 이다. */
  readonly alert: string | null;
  /** 삭제를 막는 평가나 판정이 있으면 그 알림의 말. */
  readonly blocked?: BlockedNotice | null;
  /** 값을 읽은 뒤의 다시 읽기가 실패하는 중이면 그 시작과 까닭. `facts` 의 값은 앞서 읽은 것이다. */
  readonly staleRead?: ReadFailureAlertProps | null;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

/** 지식베이스를 삭제하기 전에 묻는 창. */
export function KnowledgeBaseDeleteDialog({
  knowledgeBaseName,
  facts,
  status,
  pending,
  alert,
  blocked = null,
  staleRead = null,
  onSubmit,
  onClose,
}: KnowledgeBaseDeleteDialogProps) {
  return (
    <Dialog
      title={`${knowledgeBaseName} 지식베이스를 삭제합니다`}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            {blocked === null ? "취소" : "닫기"}
          </Button>
          <Button
            variant="danger"
            loading={pending}
            disabled={facts === null || blocked !== null}
            onClick={onSubmit}
          >
            지식베이스 삭제
          </Button>
        </>
      }
    >
      {alert === null ? null : (
        <Alert tone="danger" title="지식베이스를 삭제하지 못했습니다">
          {alert}
        </Alert>
      )}
      {staleRead === null ? null : <ReadFailureAlert {...staleRead} />}
      {blocked === null ? null : <BlockedAlert {...blocked} />}
      {facts === null ? (
        <p className="text-body text-text-muted">{STATUS_TEXT[status ?? "reading"]}</p>
      ) : (
        <dl className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-4 py-3 text-body">
          <div className="flex justify-between gap-6">
            <dt className="text-text-muted">지워지는 조각</dt>
            <dd className="m-0 shrink-0">
              <Mono>{count(facts.chunks)}</Mono>개
            </dd>
          </div>
          <div className="flex justify-between gap-6">
            <dt className="text-text-muted">
              이 지식베이스를 가리키는 <Mono>reader</Mono> 토큰
            </dt>
            <dd className="m-0 shrink-0">
              <Mono>{count(facts.readerTokens)}</Mono>개
            </dd>
          </div>
          <div className="flex justify-between gap-6">
            <dt className="text-text-muted">함께 삭제되는 평가 실행</dt>
            <dd className="m-0 min-w-0 text-right">
              <Mono>{runsToDeleteText(facts.evaluationRuns)}</Mono>
            </dd>
          </div>
          <div className="flex justify-between gap-6">
            <dt className="text-text-muted">함께 삭제되는 평가 일정</dt>
            <dd className="m-0 min-w-0 text-right">
              <Mono>{schedulesToDeleteText(facts.evaluationSchedules)}</Mono>
            </dd>
          </div>
          <div className="flex justify-between gap-6">
            <dt className="text-text-muted">현재 색인 버전</dt>
            <dd className="m-0 shrink-0 font-mono text-mono">{facts.version}</dd>
          </div>
        </dl>
      )}
      <div className="flex flex-col gap-3">
        <p className="text-body">
          지식베이스와 그 조각, 이 지식베이스로 돌린 평가 실행과 일정을 바로 삭제합니다. 되돌릴 수
          없습니다.
        </p>
        {facts === null ? null : (
          <ul className="m-0 flex list-disc flex-col gap-2 pl-4 text-small text-text-muted">
            <li className="wrap-anywhere">
              문서와 원본 파일, 그룹
              {facts.groupNames.length === 0 ? "" : `(${facts.groupNames.join(", ")})`}, 평가 세트는
              남습니다. 같은 설정으로 다시 생성하고 그룹을 넣으면 색인을 다시 만듭니다.
            </li>
            <li>
              이 지식베이스를 가리키던 토큰은 남지만 이 지식베이스를 더는 찾지 못합니다. 토큰
              화면에서 회수하거나 새로 발급하세요.
            </li>
          </ul>
        )}
      </div>
    </Dialog>
  );
}
