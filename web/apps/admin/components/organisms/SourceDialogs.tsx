// 원천 화면의 확인 창 넷(admin 명세 "화면", 그려 둔 보드 src-sync, src-cancel, src-delete, src-group-confirm). 지금 동기화(옵션
// 둘), 동기화 취소, 원천 지우기, 원천의 그룹 바꾸기다. 서버 요청은 모르고 처리기로 받는다. 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지 않는다. 요청이 실패하면
// 창 안에 알림이 서고 창은 그대로 둔다(쓰는 쪽이 닫을 때만 닫는다). 그룹 바꾸기 창은 예외로, 누르면 쓰는 쪽이 바로 닫고
// 저장의 결과는 설정 화면이 알린다.
import { Button } from "@rag-engine/ui";
import { useState } from "react";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { SyncOptions } from "../../api/sources";
import { count } from "../../format/time";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

function DialogFailure({
  title,
  failure,
}: {
  readonly title: string;
  readonly failure: RequestFailure | null;
}) {
  if (failure === null) {
    return null;
  }
  const { message, requestId } = describeFailure(failure);
  return <FailureAlert title={title} message={message} requestId={requestId} />;
}

interface OptionProps {
  readonly label: string;
  readonly help: string;
  readonly checked: boolean;
  readonly onChange: (checked: boolean) => void;
}

function Option({ label, help, checked, onChange }: OptionProps) {
  return (
    <label className="flex cursor-pointer items-start gap-3">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => {
          onChange(event.currentTarget.checked);
        }}
        className="mt-1 accent-accent"
      />
      <span className="flex flex-col gap-1">
        <span className="text-body font-medium">{label}</span>
        <span className="text-small text-text-muted">{help}</span>
      </span>
    </label>
  );
}

interface SyncDialogProps {
  readonly name: string;
  /** 서버 폴더 원천이면 그 폴더. */
  readonly folder: string | null;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onStart: (options: SyncOptions) => void;
  readonly onClose: () => void;
}

export function SyncDialog({ name, folder, pending, failure, onStart, onClose }: SyncDialogProps) {
  const [reread, setReread] = useState(false);
  const [applyEmpty, setApplyEmpty] = useState(false);
  return (
    <Dialog
      title={
        <>
          <Mono>{name}</Mono>를 지금 동기화합니다
        </>
      }
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button
            variant="primary"
            loading={pending}
            onClick={() => {
              onStart({ reread, applyEmpty });
            }}
          >
            동기화 시작
          </Button>
        </>
      }
    >
      <p className="text-body">
        {folder === null ? (
          "폴더를 지금 읽어"
        ) : (
          <>
            폴더 <Mono>{folder}</Mono>를 지금 읽어
          </>
        )}{" "}
        바뀐 문서를 반영합니다. 보통은 수정 시각이나 크기가 바뀐 파일만 다시 읽습니다.
      </p>
      <div className="flex flex-col gap-3">
        <Option
          label="모두 다시 읽기"
          help="수정 시각과 크기가 그대로인 파일도 모두 다시 읽습니다. 내용만 바뀐 파일이나, 파서를 고친 뒤 실패하거나 건너뛴 문서를 다시 처리할 때 켜세요. 파일이 많으면 오래 걸립니다."
          checked={reread}
          onChange={setReread}
        />
        <Option
          label="빈 목록도 반영"
          help="폴더에 문서가 될 파일이 하나도 없어도 그대로 반영합니다. 켜고 돌리면 이 원천의 문서가 모두 검색에서 빠집니다. 폴더를 정말 비웠을 때만 켜세요. 폴더가 없거나 읽지 못하면 켜도 실패합니다."
          checked={applyEmpty}
          onChange={setApplyEmpty}
        />
      </div>
      <DialogFailure title="동기화를 시작하지 못했습니다" failure={failure} />
    </Dialog>
  );
}

interface CancelSyncDialogProps {
  readonly name: string;
  /** 다음 일정이 오는 시각(화면 글자). 일정이 없으면 null 이다. */
  readonly nextRun: string | null;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function CancelSyncDialog({
  name,
  nextRun,
  pending,
  failure,
  onConfirm,
  onClose,
}: CancelSyncDialogProps) {
  return (
    <Dialog
      title="동기화를 취소합니다"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            계속하기
          </Button>
          <Button variant="primary" loading={pending} onClick={onConfirm}>
            동기화 취소
          </Button>
        </>
      }
    >
      <p className="text-body">
        <Mono>{name}</Mono>의 동기화를 멈춥니다. 이미 반영된 문서는 그대로 남습니다. 원천에서 사라진
        문서 가운데 아직 지우지 않은 것은 지우지 않습니다.
      </p>
      <p className="text-small text-text-muted">
        이번 동기화는 취소됨으로 기록에 남습니다.{" "}
        {nextRun === null ? (
          "다음 일정은 없습니다."
        ) : (
          <>
            다음 일정 <Mono>{nextRun}</Mono>에는 그대로 동기화합니다.
          </>
        )}
      </p>
      <DialogFailure title="동기화를 취소하지 못했습니다" failure={failure} />
    </Dialog>
  );
}

interface DeleteSourceDialogProps {
  readonly name: string;
  readonly documents: number;
  /** 서버 폴더 원천이면 참이다. 폴더의 파일은 건드리지 않는다고 알린다. */
  readonly pull: boolean;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function DeleteSourceDialog({
  name,
  documents,
  pull,
  pending,
  failure,
  onConfirm,
  onClose,
}: DeleteSourceDialogProps) {
  return (
    <Dialog
      title={
        <>
          <Mono>{name}</Mono>를 지웁니다
        </>
      }
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="danger" loading={pending} onClick={onConfirm}>
            지우기
          </Button>
        </>
      }
    >
      <p className="text-body">
        이 원천의 문서 {count(documents)}건이 곧바로 검색에서 빠지고
        {pull
          ? " 일정이 멈춥니다. 서버 폴더의 파일은 건드리지 않습니다."
          : " 새 문서를 받지 않습니다."}
      </p>
      <p className="text-small text-text-muted">
        보관 기간 안에는 원천 목록의 &quot;지운 원천도 보기&quot;에서 복구할 수 있습니다. 그 뒤에는
        문서와 함께 완전히 지웁니다.
      </p>
      <DialogFailure title="원천을 지우지 못했습니다" failure={failure} />
    </Dialog>
  );
}

interface MoveGroupDialogProps {
  readonly name: string;
  /** 옮길 문서 수와 지식베이스마다의 일(`format/groups.ts` 의 `moveLinesOf`). */
  readonly lines: readonly string[];
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function MoveGroupDialog({ name, lines, onConfirm, onClose }: MoveGroupDialogProps) {
  return (
    <Dialog
      title={
        <>
          <Mono>{name}</Mono>의 그룹을 바꿉니다
        </>
      }
      onClose={onClose}
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            취소
          </Button>
          <Button variant="primary" onClick={onConfirm}>
            그룹 바꾸기
          </Button>
        </>
      }
    >
      <ul className="m-0 flex list-disc flex-col gap-2 pl-4 text-body">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </Dialog>
  );
}
